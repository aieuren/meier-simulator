"""Tester för analystabellerna och SQLite-exporten."""

from __future__ import annotations

import json
import sqlite3

from meier import protocol, tables


def _record(game: int = 1, **overrides) -> dict:
    """En liten men komplett matchpost i rätt version."""
    rec = {
        "schema": protocol.SCHEMA,
        "version": protocol.VERSION,
        "game": game,
        "mode": "policy",
        "rounds": 1,
        "rounds_count": 1,
        "players_count": 2,
        "lives_per_player": 1,
        "winner": "A",
        "winner_role": "a",
        "starter": "A",
        "order": ["A", "B"],
        "elimination_order": ["B"],
        "lives": {"A": 1, "B": 0},
        "started_at": 100.0,
        "finished_at": 100.5,
        "players": [
            {
                "index": 0,
                "role": "a",
                "name": "A",
                "uses_llm": False,
                "lives_at_start": 1,
                "params": {
                    "försiktighet": 0.5,
                    "statistiktilltro": 0.5,
                    "oförutsägbarhet": 0.2,
                    "motståndarkoll": 0.5,
                },
            },
            {
                "index": 1,
                "role": "b",
                "name": "B",
                "uses_llm": False,
                "lives_at_start": 1,
                "params": {
                    "försiktighet": 0.1,
                    "statistiktilltro": 0.9,
                    "oförutsägbarhet": 0.8,
                    "motståndarkoll": 0.0,
                },
            },
        ],
        "player_stats": {
            "A": {
                "claims": 1,
                "unseen": 0,
                "bluffs": 1,
                "truths": 0,
                "decisions": 1,
                "raises": 0,
                "passes": 0,
                "calls": 1,
                "calls_won": 1,
                "calls_lost": 0,
                "lives_lost": 0,
                "eliminated": False,
            },
            "B": {
                "claims": 1,
                "unseen": 0,
                "bluffs": 0,
                "truths": 1,
                "decisions": 0,
                "raises": 0,
                "passes": 0,
                "calls": 0,
                "calls_won": 0,
                "calls_lost": 0,
                "lives_lost": 1,
                "eliminated": True,
            },
        },
        "round_rows": [
            {
                "round": 1,
                "dice": [6, 4],
                "start_shown": 64,
                "end_shown": 64,
                "rolls": 1,
                "actions": 2,
                "claims": 1,
                "unseen": 0,
                "passes": 0,
                "calls": 1,
                "lives_lost": 1,
                "losers": ["B"],
                "first_claim": 65,
                "last_claim": 65,
                "caller": "A",
                "caller_loses": False,
                "ended_by": "syna",
            }
        ],
        "reads": [
            {
                "agent": "A",
                "role": "a",
                "profiles": [
                    {
                        "opponent": "B",
                        "profile": {
                            "call_rate": 0.3,
                            "bluff_rate": 0.4,
                            "predictability": 0.9,
                            "guessed": {
                                "försiktighet": 0.8,
                                "statistiktilltro": 0.5,
                            },
                            "kind": "försiktig",
                            "call_confidence": 0.5,
                            "bluff_confidence": 0.5,
                            "source": "statistik",
                        },
                        "evidence": {
                            "claims_looked": 1,
                            "claims_unlooked": 0,
                            "claims_sent_on": 0,
                            "claims_full_lap": 0,
                            "revealed": 1,
                            "revealed_bluffs": 0,
                            "decisions": 0,
                            "calls": 0,
                        },
                    }
                ],
            }
        ],
        "events": [
            {"kind": "roll", "round": 1, "dice": [6, 4], "shown": 64},
            {
                "kind": "action",
                "round": 1,
                "action": "påstå",
                "player": "b",
                "player_name": "B",
                "claim": 65,
                "previous_claim": 64,
                "dice": [6, 4],
                "shown": 64,
                "actor_lives": 1,
                "active_players": 2,
            },
            {
                "kind": "action",
                "round": 1,
                "action": "syna",
                "player": "a",
                "player_name": "A",
                "claim": 65,
                "previous_claim": 65,
                "dice": [6, 4],
                "shown": 64,
                "actor_lives": 1,
                "active_players": 2,
                "caller_loses": False,
                "holder_name": "B",
                "belief": 0.42,
                "best_action": "syna",
                "best_value": 0.11,
                "noise_cost": 0.0,
                "options": [
                    {"action": "syna", "base": 0.11, "value": 0.11},
                    {"action": "skicka", "claim": 65, "base": -0.2, "value": -0.2},
                ],
            },
            {"kind": "life", "round": 1, "player_name": "B", "lives_lost": 1},
            {"kind": "game_over", "round": 1, "player_name": "A"},
        ],
        "usage": {"calls": 0, "total": {"total_tokens": 0}},
    }
    rec.update(overrides)
    return rec


def test_build_gives_one_row_per_thing():
    """Tabellerna ska ha rätt korn: en rad per match, spelare, åtgärd, omgång, bedömning."""
    data = tables.build([_record(1), _record(2)], source="s.jsonl")
    assert len(data["match"]) == 2
    assert len(data["player_match"]) == 4
    assert len(data["action"]) == 4
    assert len(data["round"]) == 2
    # En bedömning per match: bilden som gjordes när matchen var slut.
    assert len(data["read"]) == 2
    assert tables.counts(data)["match"] == 2


def test_match_row_has_the_match_level_facts():
    [row] = tables.build([_record()], source="s.jsonl")["match"]
    assert row["source"] == "s.jsonl"
    assert row["mode"] == "policy"
    assert row["starter_won"] is True
    assert row["calls"] == 1
    assert row["caller_wins"] == 1
    assert row["claims"] == 2
    assert row["bluffs"] == 1
    assert row["duration_s"] == 0.5


def test_failed_matches_only_reach_the_match_table():
    """Ett bortfall ska synas i match-tabellen men inte ge tomma spelar- eller åtgärdsrader."""
    failed = {
        "schema": protocol.SCHEMA,
        "version": protocol.VERSION,
        "game": 3,
        "failed": True,
        "kind": "llm",
        "error": "503",
    }
    data = tables.build([_record(1), failed], source="s.jsonl")
    assert len(data["match"]) == 2
    assert data["match"][1]["failed"] is True
    assert data["match"][1]["winner"] is None
    assert len(data["player_match"]) == 2
    assert len(data["action"]) == 2


def test_player_match_carries_truth_and_rates():
    rows = {row["player"]: row for row in tables.build([_record()])["player_match"]}
    assert rows["A"]["won"] is True
    assert rows["B"]["eliminated"] is True
    assert rows["A"]["bluff_rate"] == 1.0
    assert rows["B"]["bluff_rate"] == 0.0
    assert rows["A"]["call_success_rate"] == 1.0
    # Förmågorna är det som gör att två serier kan jämföras.
    assert rows["B"]["oförutsägbarhet"] == 0.8
    assert rows["B"]["position"] == 1


def test_player_match_carries_the_lookahead_from_the_profile():
    """Kolumnen forutseende kommer ur profilen, inte ur taktikens tal."""
    rec = _record()
    rec["players"][0]["params"]["förutseende"] = 0.75
    rec["players"][1]["params"].pop("förutseende", None)
    rows = {row["player"]: row for row in tables.build([rec])["player_match"]}
    assert rows["A"]["forutseende"] == 0.75
    # En post utan värdet ger en tom kolumn, inte noll.
    assert rows["B"]["forutseende"] is None


def test_action_row_carries_the_decision_basis():
    """Regelspelarens vägning ska bli kolumner, inte ligga kvar som en lista."""
    rows = tables.build([_record()])["action"]
    påstående, syn = rows
    assert påstående["action"] == "påstå"
    assert påstående["claim_true"] is False
    assert påstående["bluff"] is True
    assert påstående["claim_steps"] == 1
    assert påstående["dice_high"] == 6 and påstående["dice_low"] == 4
    assert påstående["round_seq"] == 1
    assert syn["action"] == "syna"
    assert syn["belief"] == 0.42
    assert syn["ev_syna"] == 0.11
    assert syn["ev_skicka"] == -0.2
    assert syn["ev_sla"] is None
    assert syn["ev_chosen"] == 0.11
    assert syn["caller_loses"] is False
    assert syn["holder"] == "B"
    assert syn["round_seq"] == 2


def test_round_rows_come_from_the_record():
    [row] = tables.build([_record()])["round"]
    assert row["ended_by"] == "syna"
    assert row["losers"] == "B"
    assert row["first_claim"] == 65
    assert row["calls"] == 1


def test_match_row_says_when_the_match_was_aborted():
    """Avbrottet ska gå att fråga på i tabellerna, inte bara läsas i loggen."""
    post = _record()
    post["aborted"] = True
    [row] = tables.build([post])["match"]
    assert row["aborted"] is True
    assert tables.build([_record()])["match"][0]["aborted"] is False


def test_read_rows_pair_the_profile_with_the_truth():
    """Läsbilden ska gå att jämföra med motståndarens sanna förmågor."""
    [row] = tables.build([_record()])["read"]
    assert row["reader"] == "A" and row["target"] == "B"
    assert row["predictability"] == 0.9
    assert row["true_oförutsägbarhet"] == 0.8
    assert row["true_predictability"] == 0.2
    # Bedömaren trodde 0,9, sanningen var 0,2: felet är positivt.
    assert row["predictability_error"] == 0.7
    assert row["decisions_seen"] == 0


def test_read_rows_carry_the_guesses_as_numbers():
    """Gissningarna ska vara tal i tabellen, annars går de inte att korrelera."""
    [row] = tables.build([_record()])["read"]
    assert row["guessed_försiktighet"] == 0.8
    assert row["guessed_statistiktilltro"] == 0.5
    # En egenskap som inte gissades är tom, inte noll.
    assert row["guessed_oförutsägbarhet"] is None
    # Felet räknas mot motståndarens sanna värde, som övriga skattningar.
    assert row["försiktighet_error"] == round(0.8 - row["true_försiktighet"], 4)
    assert row["oförutsägbarhet_error"] is None


def test_a_guess_can_be_correlated_with_the_truth():
    """Det analysen frågade efter: korrelation mellan gissning och sanning.

    Frågespråket ska räkna den ur tabellen, inte returnera tomt för att
    gissningen ligger i en textkolumn.
    """
    from meier import query

    data = tables.build([_record(i) for i in range(1, 6)])
    # Gissningen varierar rad för rad; sanningen är densamma (0,1) för alla.
    for i, row in enumerate(data["read"]):
        row["guessed_försiktighet"] = round(0.1 + 0.05 * i, 4)
        row["true_försiktighet"] = round(0.1 + 0.05 * i, 4)
    svar = query.run(
        data,
        {
            "table": "read",
            "metrics": [
                {"fn": "correlate", "col": "guessed_försiktighet", "col2": "true_försiktighet"}
            ],
        },
    )
    assert svar["columns"] == ["corr_guessed_försiktighet_true_försiktighet"]
    # Gissningen följer sanningen exakt, så korrelationen är 1.
    assert svar["rows"] == [[1.0]]


def test_columns_match_the_declared_schema():
    """Varje rad ska ha exakt de kolumner som datamodellen lovar."""
    data = tables.build([_record()])
    for name, rows in data.items():
        columns = [column for column, _, _ in tables.TABLES[name]["columns"]]
        for row in rows:
            assert list(row) == columns, name


def test_schema_text_lists_every_table_and_column():
    text = tables.render_schema()
    for name, spec in tables.TABLES.items():
        assert name in text
        for column, _, _ in spec["columns"]:
            assert column in text


def test_write_sqlite_round_trip(tmp_path):
    data = tables.build([_record(1), _record(2)], source="s.jsonl")
    path = tables.write_sqlite(data, tmp_path / "ut" / "meier.sqlite")
    conn = sqlite3.connect(path)
    try:
        names = {row[0] for row in conn.execute("select name from sqlite_master")}
        assert names == set(tables.TABLES)
        assert conn.execute("select count(*) from action").fetchone()[0] == 4
        row = conn.execute(
            "select reader, target, predictability, true_predictability from read"
        ).fetchone()
        assert row == ("A", "B", 0.9, 0.2)
        # Booleska värden lagras som 0/1, så SQL kan räkna på dem.
        won = conn.execute("select won from player_match where player = 'A'").fetchone()
        assert won == (1,)
    finally:
        conn.close()


def test_write_sqlite_replaces_an_old_export(tmp_path):
    """Exporten skrivs om från grunden: den är en avbild, inte en källa."""
    path = tmp_path / "meier.sqlite"
    tables.write_sqlite(tables.build([_record(1)]), path)
    tables.write_sqlite(tables.build([_record(1), _record(2)]), path)
    conn = sqlite3.connect(path)
    try:
        assert conn.execute("select count(*) from match").fetchone()[0] == 2
    finally:
        conn.close()


def test_record_without_round_rows_derives_them():
    """Äldre poster i samma version kan sakna omgångsrader; då räknas de fram."""
    rec = _record()
    rec.pop("round_rows")
    [row] = tables.build([rec])["round"]
    assert row["ended_by"] == "syna"
    assert row["actions"] == 2


def test_json_column_values_are_serialisable():
    """Allt som hamnar i en tabell ska gå att skriva som JSON."""
    data = tables.build([_record()])
    for rows in data.values():
        for row in rows:
            json.dumps(row)


def test_action_row_marks_an_own_call_after_a_full_lap():
    """Egen synen efter ett helt varv ska gå att skilja från alla andra synar.

    Utan märkningen kan frågan "hur ofta synar någon sitt eget påstående, och
    hur går det?" inte ställas, för raden ser ut som vilken syn som helst.
    """
    post = _record()
    post["events"][2]["lap_end"] = True
    post["events"][2]["knew_false"] = True
    påstående, syn = tables.build([post])["action"]
    assert påstående["lap_end"] is False, "en vanlig påståenderad hör inte till varvet"
    assert påstående["knew_false"] is None
    assert syn["lap_end"] is True
    assert syn["knew_false"] is True


def test_a_blind_own_call_leaves_the_knowledge_empty():
    """Påstod spelaren utan att titta finns ingen kunskap att bokföra."""
    post = _record()
    post["events"][2]["lap_end"] = True
    post["events"][2]["knew_false"] = None
    _, syn = tables.build([post])["action"]
    assert syn["lap_end"] is True
    assert syn["knew_false"] is None
