"""Test för simuleringsanalysen: tabellerna, översikten och frågeflödet."""

from __future__ import annotations

import json

from meier import simanalys


def _spelare(namn, roll, *, vinster, matcher=3, taktik="default", slump=False, params=None):
    return {
        "roll": roll,
        "namn": namn,
        "slump": slump,
        "params": params
        or {"försiktighet": 0.5, "statistiktilltro": 0.5, "oförutsägbarhet": 0.2, "motståndarkoll": 0.0},
        "taktik": taktik,
        "matcher": matcher,
        "vinster": vinster,
        "vinst_andel": round(vinster / matcher, 4) if matcher else None,
        "bluff_andel": 0.25,
        "syn_andel": 0.2,
        "syn_ratt": 0.5,
    }


def _rad(nr, spelare, *, matcher=3, liv=3, avbrutna=0, bortfall=0):
    flest = max(spelare, key=lambda s: s["vinster"], default=None)
    return {
        "typ": "simulering",
        "version": 1,
        "simulering": nr,
        "matcher": matcher,
        "liv": liv,
        "avbrutna": avbrutna,
        "bortfall": bortfall,
        "started_at": 1000.0 + nr,
        "finished_at": 1010.0 + nr,
        "spelare": spelare,
        "flest_vinster": (
            {"namn": flest["namn"], "vinster": flest["vinster"]} if flest else None
        ),
    }


def _rader():
    return [
        _rad(
            1,
            [
                _spelare("Axel", "axel", vinster=1),
                _spelare("Slumpen 1", "slump1", vinster=2, slump=True, taktik="kallhamrad"),
            ],
        ),
        _rad(
            2,
            [
                _spelare("Axel", "axel", vinster=0),
                _spelare("Slumpen 1", "slump1", vinster=3, slump=True, taktik="kallhamrad"),
            ],
        ),
    ]


def test_build_gives_one_simulation_row_and_one_row_per_player():
    tables = simanalys.build({"a.jsonl": _rader()})

    assert len(tables["simulation"]) == 2
    assert len(tables["sim_player"]) == 4
    forsta = tables["simulation"][0]
    assert forsta["simulation"] == 1
    assert forsta["matches"] == 3
    assert forsta["players"] == 2
    assert forsta["duration_s"] == 10.0
    assert forsta["top_player"] == "Slumpen 1"
    assert forsta["top_wins"] == 2

    axel = [p for p in tables["sim_player"] if p["player"] == "Axel"][0]
    assert axel["role"] == "axel"
    assert axel["is_random"] is False
    assert axel["försiktighet"] == 0.5
    assert axel["tactic"] == "default"
    assert axel["wins"] == 1
    assert axel["win_rate"] == 0.3333


def test_won_most_needs_a_win_and_counts_a_shared_top():
    tables = simanalys.build(
        {
            "a.jsonl": [
                _rad(
                    1,
                    [
                        _spelare("Axel", "axel", vinster=0),
                        _spelare("Slumpen 1", "slump1", vinster=0, slump=True),
                    ],
                ),
                _rad(
                    2,
                    [
                        _spelare("Axel", "axel", vinster=2),
                        _spelare("Slumpen 1", "slump1", vinster=2, slump=True),
                    ],
                ),
            ]
        }
    )

    forsta = [p for p in tables["sim_player"] if p["simulation"] == 1]
    assert [p["won_most"] for p in forsta] == [False, False]
    andra = [p for p in tables["sim_player"] if p["simulation"] == 2]
    assert [p["won_most"] for p in andra] == [True, True]


def test_parse_skips_rows_that_are_not_simulations():
    text = "\n".join(
        [
            json.dumps(_rader()[0]),
            json.dumps({"schema": "meier-match", "version": 3}),
            "inte json",
            "",
            json.dumps({"typ": "simulering", "version": 99}),
        ]
    )

    rader, overhoppade = simanalys.parse_text(text)

    assert len(rader) == 1
    assert overhoppade == 3


def test_digest_counts_simulations_and_weighs_tactics_by_match():
    digest = simanalys.build_digest({"a.jsonl": _rader()})

    assert digest["simulations"] == 2
    assert digest["matches_total"] == 6
    assert digest["table_rows"] == {"simulation": 2, "sim_player": 4}
    kallhamrad = digest["tactics"]["kallhamrad"]
    assert kallhamrad == {"draws": 2, "matches": 6, "wins": 5, "win_rate": 0.8333}
    text = simanalys.render_digest_text(digest)
    assert "2 simuleringar" in text
    assert "PER TAKTIK" in text
    assert "sim_player" in text
    # Modellen ska veta att materialet inte har matcher eller enskilda beslut.
    assert "Inga matcher, händelser eller omgångar" in text


class _StubLLM:
    """Svarar med de meddelanden den får, i tur och ordning."""

    last_usage = {"total_tokens": 11}

    def __init__(self, *payloads: str):
        self.payloads = list(payloads)
        self.users: list[str] = []

    def complete(self, system, user, *, json_mode=False):
        self.users.append(user)
        return self.payloads.pop(0) if self.payloads else "{}"


def test_ask_runs_queries_against_the_sim_tables():
    """Frågan ska köras mot simtabellerna, inte mot matchtabellerna."""
    tables = simanalys.build({"a.jsonl": _rader()})
    plan = json.dumps(
        {
            "queries": [
                {
                    "table": "sim_player",
                    "group": ["tactic"],
                    "metrics": [{"fn": "sum", "col": "wins"}],
                }
            ]
        }
    )
    answer = json.dumps({"answer": "Kallhamrad vann mest.", "chart": None, "followups": []})
    llm = _StubLLM(plan, answer)

    digest = simanalys.build_digest({"a.jsonl": _rader()})
    result = simanalys.ask(tables, digest, "Vem vinner?", client=llm)

    assert result["answer"] == "Kallhamrad vann mest."
    assert result["queries"][0]["columns"] == ["tactic", "sum_wins"]
    assert result["queries"][0]["rows"] == [["default", 1.0], ["kallhamrad", 5.0]]
    assert result["usage"] == {"total_tokens": 11}


def test_ask_says_when_a_match_column_does_not_exist():
    """En fråga mot matchtabellen ska bli ett fel, inte tyst tomt svar."""
    tables = simanalys.build({"a.jsonl": _rader()})
    plan = json.dumps({"queries": [{"table": "match", "metrics": [{"fn": "count"}]}]})
    answer = json.dumps({"answer": "Går inte.", "chart": None, "followups": []})
    llm = _StubLLM(plan, json.dumps({"queries": []}), answer)

    digest = simanalys.build_digest({"a.jsonl": _rader()})
    result = simanalys.ask(tables, digest, "Hur?", client=llm)

    assert result["queries"][0]["error"]
    assert "sim_player" in result["queries"][0]["error"]
