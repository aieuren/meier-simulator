"""Tester för batchkörning och statistik (utan riktiga LLM-anrop)."""

import json

from meier import analysis, match, rules
from meier.agents.base import Role
from meier.agents.reader import OpponentReader
from meier.agents.roster import ROSTER, make_rule_player
from meier.agents.player import MeierPlayerAgent


class ScriptedLLM:
    """LLM som svarar enligt ett manus, så att en match blir deterministisk."""

    def __init__(self, claims=None, actions=None):
        self.claims = list(claims or [])
        self.actions = list(actions or [])
        self._claim_i = 0
        self._act_i = 0

    def _next_claim(self, default):
        if self._claim_i < len(self.claims):
            v = self.claims[self._claim_i]
            self._claim_i += 1
            return v
        return default

    def complete(self, system, user, *, json_mode=False):
        if "MÅSTE säga" in user or "utan att titta" in user:
            return '{"claim": %s, "line": "höjer", "reasoning": "t"}' % self._next_claim(52)
        if "DITT VAL" in user:
            act = self.actions[self._act_i] if self._act_i < len(self.actions) else "syna"
            self._act_i += 1
            if act == "slå":
                return (
                    '{"action": "slå", "claim": %s, "line": "slår", "reasoning": "t"}'
                    % self._next_claim(66)
                )
            return '{"action": "%s", "line": "ok", "reasoning": "t"}' % act
        return '{"claim": %s, "line": "säger", "reasoning": "t"}' % self._next_claim(52)


def make_agents(role_keys, **kwargs):
    """Agentfabrik för tester: alla får ett manus som synar direkt."""
    agents = []
    for key in role_keys:
        role = Role(key=key, name=f"Spelare-{key}", description="test", style="spela")
        agents.append(MeierPlayerAgent(role=role, llm=ScriptedLLM(claims=[31], actions=["syna"])))
    return agents


def test_play_match_records_structure(monkeypatch):
    monkeypatch.setattr(match, "_new_agents", make_agents)
    rec = match.play_match(["a", "b", "c"], game=1)
    d = rec.to_dict()

    # Går att serialisera till JSON (kravet för analysfilen).
    json.dumps(d, ensure_ascii=False)

    assert d["game"] == 1
    assert len(d["players"]) == 3
    assert d["winner"] in [p["name"] for p in d["players"]]
    assert d["rounds"] >= 1
    assert set(d["lives"]) == {p["name"] for p in d["players"]}

    # Varje match ska ha minst en syn och en livsrad.
    kinds = {e["kind"] for e in d["events"]}
    assert "roll" in kinds and "action" in kinds and "life" in kinds

    # Alla spelare finns i per-spelar-statistiken.
    for p in d["players"]:
        assert p["name"] in d["player_stats"]


def test_events_carry_analysis_fields(monkeypatch):
    monkeypatch.setattr(match, "_new_agents", make_agents)
    rec = match.play_match(["a", "b"]).to_dict()
    call = next(e for e in rec["events"] if e.get("action") == "syna")
    # Synen ska bära med sig vem som förlorade och livsställningen.
    assert call["caller_loses"] in (True, False)
    assert call["actor_lives"] is not None
    assert call["active_players"] is not None
    assert call["accepted_claim"] is not None


def test_summarize_aggregates_roles(monkeypatch):
    monkeypatch.setattr(match, "_new_agents", make_agents)
    records = [match.play_match(["a", "b"], game=g).to_dict() for g in range(4)]
    stats = match.summarize(records)

    assert stats["games"] == 4
    assert set(stats["roles"]) == {"a", "b"}
    for b in stats["roles"].values():
        assert b["games"] == 4
        assert 0.0 <= b["win_rate"] <= 1.0
        assert 0.0 <= b["bluff_rate"] <= 1.0
        assert 0.0 <= b["unseen_rate"] <= 1.0
        assert b["wins"] <= b["games"]
    # Vinnarna fördelas på rollerna och antalet stämmer.
    assert sum(stats["winner_counts"].values()) == 4


def test_summarize_adds_up_the_models_that_answered():
    """Sammanställningen ska visa modellerna även när loggen lästs från disk."""
    base = {
        "players": [
            {
                "role": "a",
                "name": "A",
                "index": 0,
                "lives_lost": 0,
                "claims": 0,
                "visible_claims": 0,
                "bluffs": 0,
                "unseen_claims": 0,
                "decisions": 0,
                "passes": 0,
                "raises": 0,
                "calls": 0,
                "calls_won": 0,
            }
        ],
        "events": [],
        "player_stats": {},
        "winner_role": "a",
        "winner_name": "A",
        "starter": "A",
        "rounds": 3,
    }
    recs = [
        {**base, "game": 1, "usage": {"models": {"gemini-x": 4}}},
        {**base, "game": 2, "usage": {"models": {"gemini-x": 2, "reserv-y": 3}}},
    ]
    stats = match.summarize(recs)
    assert stats["tokens"]["models"] == {"gemini-x": 6, "reserv-y": 3}


def test_jsonl_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(match, "_new_agents", make_agents)
    records = [match.play_match(["a", "b"], game=g) for g in range(3)]
    path = tmp_path / "m.jsonl"
    n = match.write_jsonl(records, path)
    assert n == 3
    back = match.read_jsonl(path)
    assert len(back) == 3
    assert back[0]["game"] == 0
    # Sammanfattningen ska kunna räknas fram ur den återlästa filen.
    assert match.summarize(back)["games"] == 3


def test_run_matches_numbers_the_games(monkeypatch):
    monkeypatch.setattr(match, "_new_agents", make_agents)
    recs = list(match.run_matches(["a", "b"], 3))
    assert [r.game for r in recs] == [1, 2, 3]


# -- En kraschad match får inte fälla serien ---------------------------------


def test_progress_reports_each_round(monkeypatch):
    """Omgången ska rapporteras medan matchen spelas, inte bara vid start.

    En match tar minuter. Utan rapporter står statusraden still och ser ut att
    ha fastnat, trots att allt går som det ska.
    """
    monkeypatch.setattr(match, "_new_agents", make_agents)
    seen: list[tuple[int, int]] = []

    def on_match_progress(game, round_no, alive):
        seen.append((game, round_no))

    list(match.run_matches(["a", "b"], 1, on_match_progress=on_match_progress))

    assert seen, "progress ska rapporteras minst en gång per match"
    assert {g for g, _ in seen} == {1}
    # Första rapporten är omgång 1, och rundnumret får aldrig gå bakåt.
    assert seen[0][1] == 1
    assert [r for _, r in seen] == sorted(r for _, r in seen)


def test_on_match_done_runs_when_a_match_is_finished(monkeypatch):
    """on_match_done ska komma när matchen är slut, även om den föll bort.

    Statusraden visar pågående matcher ur den kroken. En match som spelats klart
    men ännu inte skrivits får inte stå kvar som pågående.
    """
    from meier.llm import LLMError

    def flaky(role_keys, *, game=1, lives=3, decide_with_llm=True, read_with_llm=True, on_progress=None, **kwargs):
        if game == 2:
            raise LLMError("Modellen är överbelastad (503)")
        return match.GameRecord(
            game=game,
            provider="test",
            model="test",
            players=[],
            order=[],
            starter="",
            winner="",
            winner_role="",
            rounds=0,
            lives={},
            elimination_order=[],
            events=[],
            player_stats={},
        )

    done: list[int] = []
    monkeypatch.setattr(match, "play_match", flaky)
    list(match.run_matches(["a", "b"], 3, on_match_done=done.append))

    assert done == [1, 2, 3]


def test_play_match_calls_on_progress_when_a_round_ends(monkeypatch):
    """on_progress ska anropas från play_match, med omgång och antal kvar."""
    monkeypatch.setattr(match, "_new_agents", make_agents)
    seen: list[tuple[int, int]] = []

    match.play_match(
        ["a", "b"], on_progress=lambda r, k: seen.append((r, k))
    )

    assert seen, "on_progress ska anropas"
    assert seen[0][0] == 1
    assert all(1 <= kvar <= 2 for _, kvar in seen)


def test_a_failing_match_does_not_stop_the_series(monkeypatch):
    """Ett LLM-fel i match 2 ska bara kosta match 2, inte hela serien.

    Utan detta förlorade en enda 503:a alla matcher som redan spelats, eftersom
    CLI:t samlade hela serien i minnet innan den skrevs till disk.
    """
    from meier.llm import LLMError

    calls: list[int] = []

    def flaky(role_keys, *, game=1, lives=3, decide_with_llm=True, read_with_llm=True, **kwargs):
        calls.append(game)
        if game == 2:
            raise LLMError("Modellen är överbelastad (503)")
        return match.GameRecord(
            game=game,
            provider="test",
            model="test",
            players=[],
            order=[],
            starter="",
            winner="",
            winner_role="",
            rounds=0,
            lives={},
            elimination_order=[],
            events=[],
            player_stats={},
        )

    monkeypatch.setattr(match, "play_match", flaky)
    recs = list(match.run_matches(["a", "b"], 3))

    assert calls == [1, 2, 3], "alla matcher ska försökas"
    assert len(recs) == 3
    failed = [r for r in recs if isinstance(r, match.FailedMatch)]
    assert len(failed) == 1
    assert failed[0].game == 2
    assert failed[0].kind == "llm"
    assert "503" in failed[0].error


def test_failed_matches_are_written_and_excluded_from_the_summary(tmp_path, monkeypatch):
    """Bortfallet ska synas i filen men inte räknas som en spelad match."""
    from meier.llm import LLMError

    def flaky(role_keys, *, game=1, lives=3, decide_with_llm=True, read_with_llm=True, **kwargs):
        raise LLMError("överbelastad")

    monkeypatch.setattr(match, "play_match", flaky)
    recs = list(match.run_matches(["a", "b"], 2))

    path = tmp_path / "serie.jsonl"
    assert match.write_jsonl(recs, path) == 2
    back = match.read_jsonl(path)
    assert all(r.get("failed") for r in back)

    stats = match.summarize(back)
    assert stats["games"] == 0, "inget spelades"
    assert stats["attempted"] == 2
    assert stats["failed"]["count"] == 2
    assert stats["failed"]["games"] == [1, 2]
    assert stats["failed"]["reasons"] == {"llm": 2}
    # Orsaken måste följa med ut, inte bara typen. Kvotbrist och nätverksfel
    # kräver helt olika åtgärder.
    assert stats["failed"]["messages"] == ["LLMError: överbelastad"]


def test_failed_messages_are_deduplicated_and_capped(monkeypatch):
    """Samma fel två gånger ska bara visas en gång, och listan ska vara kort."""
    recs = [
        {"failed": True, "kind": "llm", "error": "LLMError: kvoten är slut"},
        {"failed": True, "kind": "llm", "error": "LLMError: kvoten är slut"},
        {"failed": True, "kind": "llm", "error": "LLMError: nätverket svarar inte"},
        {"failed": True, "kind": "llm", "error": "LLMError: modellen är överbelastad"},
        {"failed": True, "kind": "llm", "error": "LLMError: ett fjärde fel"},
    ]
    stats = match.summarize(recs)
    assert stats["failed"]["count"] == 5
    assert stats["failed"]["messages"] == [
        "LLMError: kvoten är slut",
        "LLMError: nätverket svarar inte",
        "LLMError: modellen är överbelastad",
    ]


def test_summarize_keeps_aborted_matches_out_of_the_win_counts():
    """Ett avbrott avgör ingen match: den räknas, men ingen vinner den."""
    avgjord = _rec([])
    avbruten = dict(_rec([], winner_role="b"), aborted=True)
    stats = match.summarize([avgjord, avbruten])

    assert stats["aborted"]["count"] == 1
    assert stats["aborted"]["games"] == [1]
    assert stats["winner_counts"] == {"a": 1}, "avbrottet får ingen vinnare"
    # Startspelaren A vann den avgjorda matchen. Räknades avbrottet med skulle
    # kvoten bli 1 av 2 i stället för 1 av 1.
    assert stats["starter_win_rate"] == 1.0


def test_an_aborted_match_is_recorded_and_counted(monkeypatch):
    """Tre Meier-varv i rad utan livsförlust: matchen avbryts och räknas för sig.

    Provet går hela vägen: motor, protokollpost och statistik.
    """
    def meier_agents(role_keys, **kwargs):
        return [
            MeierPlayerAgent(
                role=Role(key=k, name=f"Spelare-{k}", description="test", style="spela"),
                llm=ScriptedLLM(claims=[21] * 12, actions=["skicka"] * 12),
            )
            for k in role_keys
        ]

    monkeypatch.setattr(match, "_new_agents", meier_agents)
    rec = match.play_match(["a", "b"], game=1).to_dict()

    assert rec["aborted"] is True
    [avbrott] = [e for e in rec["events"] if e["kind"] == "abort"]
    assert avbrott["laps_in_a_row"] == 3
    stats = match.summarize([rec])
    assert stats["aborted"] == {"count": 1, "rate": 1.0, "games": [1]}
    assert stats["winner_counts"] == {}, "en avbruten match har ingen vinnare"


def test_a_played_match_records_that_it_was_not_aborted(monkeypatch):
    monkeypatch.setattr(match, "_new_agents", make_agents)
    rec = match.play_match(["a", "b"], game=1).to_dict()
    assert rec["aborted"] is False


def test_failed_messages_skip_records_without_error():
    stats = match.summarize([{"failed": True, "kind": "okänt"}])
    assert stats["failed"]["count"] == 1
    assert stats["failed"]["messages"] == []


def test_an_unexpected_error_is_not_mistaken_for_an_llm_error(monkeypatch):
    def broken(role_keys, *, game=1, lives=3, decide_with_llm=True, read_with_llm=True, **kwargs):
        raise ZeroDivisionError("bugg")

    monkeypatch.setattr(match, "play_match", broken)
    recs = list(match.run_matches(["a", "b"], 1))
    assert recs[0].kind == "oväntat"
    assert "ZeroDivisionError" in recs[0].error


# -- Protokollversionen ------------------------------------------------------


def test_post_fran_aldre_version_hoppas_over(tmp_path):
    """En post i en äldre protokollversion läses inte och räknas som överhoppad.

    Loggen är arbetsmaterial, inte en historik som måste tolkas i all evighet.
    Att hoppa över den är bättre än att gissa: en tyst feltolkning skulle ge
    trovärdiga men felaktiga siffror. Filen på disk rörs inte.
    """
    path = tmp_path / "gammal.jsonl"
    post = {
        "format": 2,
        "players": [{"index": 0, "role": "axel", "name": "A"}],
        "winner_role": "axel",
        "events": [],
        "player_stats": {},
    }
    path.write_text(json.dumps(post, ensure_ascii=False) + "\n", encoding="utf-8")

    text = path.read_text(encoding="utf-8")
    records, skipped = analysis.parse_jsonl_text(text)
    assert records == []
    assert skipped == 1
    assert json.loads(text.splitlines()[0])["format"] == 2


def test_post_med_ratt_version_lases(tmp_path):
    """En post i rätt version läses, med schema och version i klartext."""
    rec = match.play_match(["axel", "berit"], decide_with_llm=False, read_with_llm=False, lives=1).to_dict()
    path = tmp_path / "ny.jsonl"
    path.write_text(json.dumps(rec, ensure_ascii=False) + "\n", encoding="utf-8")

    records, skipped = analysis.parse_jsonl_text(path.read_text(encoding="utf-8"))
    assert skipped == 0
    assert len(records) == 1
    assert records[0]["schema"] == match.protocol.SCHEMA
    assert records[0]["version"] == match.PROTOCOL_FORMAT


# -- Det som går att räkna fram sparas inte ---------------------------------


def test_loggen_saknar_regelnamn_men_vyn_har_dem():
    """Regelnamnen (``shown_name`` m.fl.) sparas inte, men visas i detaljvyn.

    De är ``rules.name(talet)`` och kostade ~4 kB per match. Loggen bär talen;
    ``match_detail`` räknar fram namnen igen, så att gränssnittet ser samma sak
    som förut.
    """
    rec = match.play_match(["axel", "berit", "cecilia"], decide_with_llm=False, read_with_llm=False, lives=2)
    raw = rec.to_dict()
    for event in raw["events"]:
        assert "shown_name" not in event
        assert "claim_name" not in event
        assert "previous_claim_name" not in event
        assert "accepted_claim_name" not in event

    detail = match.match_detail(raw)
    events = [e for bucket in detail["rounds_list"] for e in bucket["events"]]
    assert events, "matchen ska ha händelser"
    assert all("shown_name" in e for e in events)
    # Namnet ska vara regelnamnet för talet, inte något som råkat sparas.
    for event in events:
        assert event["shown_name"] == match.rules.name(event["shown"])


def test_bilden_sparas_bara_vid_matchslut():
    """En bild per bedömare och match, tagen när matchen är slut — inte per omgång."""
    rec = match.play_match(["axel", "berit", "cecilia", "david"], decide_with_llm=False, read_with_llm=False)
    raw = rec.to_dict()
    assert "read_snapshots" not in raw, "ingen lägesbild per omgång längre"
    # Bilden är komplett: den bär etikett och källa.
    finals = [row for v in raw["reads"] for row in v["profiles"]]
    assert finals
    assert all({"kind", "source"} <= set(row["profile"]) for row in finals)


# -- Protokollet bär spelarnas förmågor -------------------------------------


def test_record_carries_player_params(monkeypatch):
    """Protokollet ska räcka för att säga vilka förmågor som spelade."""
    monkeypatch.setattr(match, "_new_agents", lambda keys, **_: match._new_agents_no_llm(keys))
    d = match.play_match(["axel", "berit"], game=1).to_dict()

    assert d["schema"] == match.protocol.SCHEMA
    assert d["version"] == match.PROTOCOL_FORMAT
    assert d["lives_per_player"] == 3
    for p in d["players"]:
        # Minnet skrivs bara ut när det är kortat: annars minns spelaren allt.
        assert set(p["params"]) == {
            "caution",
            "statistics_trust",
            "unpredictability",
            "opponent_profiling",
            "förutseende",
        }
        assert p["lives_at_start"] == 3
        # Profilens filnyckel står i posten, så en delad profil syns i loggen.
        assert p["profil"] == ROSTER[p["role"]].profile_key


def test_record_carries_the_tactic_numbers(monkeypatch):
    """Förmågorna säger vem spelaren är; taktikens tal säger hur den räknade.

    Utan dem går en serie inte att läsa i efterhand, för taktikfilen kan ha
    ändrats sedan matchen spelades.
    """
    monkeypatch.setattr(match, "_new_agents", lambda keys, **_: match._new_agents_no_llm(keys))
    d = match.play_match(["axel", "berit"], game=1).to_dict()

    for p in d["players"]:
        assert p["taktik"]
        assert "synrisk_justering" in p["taktik_tal"]
        # Förutseendet hör till profilen, inte till taktiken.
        assert p["params"]["förutseende"] == 0.0
        assert "förutseende" not in p["taktik_tal"]


def test_record_marks_rule_player_without_llm(monkeypatch):
    """En regelspelare ska gå att skilja från en LLM-spelare."""
    monkeypatch.setattr(match, "_new_agents", lambda keys, **_: match._new_agents_no_llm(keys))
    d = match.play_match(["axel", "berit"], game=1).to_dict()
    axel = next(p for p in d["players"] if p["role"] == "axel")
    assert axel["uses_llm"] is False
    assert axel["params"]["opponent_profiling"] == 0.0


# -- Spelsätt: vad som faktiskt lönar sig -----------------------------------


def _rec(events, winner_role="a", players=(("a", "A"), ("b", "B"))):
    """En minimal matchpost med givna händelser."""
    return {
        "schema": match.protocol.SCHEMA,
        "version": match.PROTOCOL_FORMAT,
        "game": 1,
        "winner_role": winner_role,
        "winner": "A" if winner_role == "a" else "B",
        "starter": "A",
        "rounds": 1,
        "players": [
            {"role": r, "name": n, "params": {"caution": 0.5}} for r, n in players
        ],
        "events": list(events),
        "player_stats": {},
        "lives": {},
        "lives_per_player": 3,
    }


def test_tactics_measures_raise_steps():
    """Ett kliv mäts i steg i ordningen, inte i talens skillnad."""
    rec = _rec(
        [
            {"action": "påstå", "player_name": "A", "claim": 52,
             "shown": 52, "truth": True},
            {"action": "slå", "player_name": "B", "claim": 62,
             "shown": 62, "truth": True, "accepted_claim": 52},
        ]
    )
    t = match.summarize([rec])["tactics"]
    # 52 har rang 14 och 62 rang 10: fyra steg i stegen, inte i talen.
    assert t["b"]["raise_steps"] == 4.0
    assert t["b"]["raises"] == 1
    assert t["a"]["raises"] == 0


def test_tactics_counts_understated_claims():
    """Att säga lägre än tärningarna ska synas som ett eget mått."""
    rec = _rec(
        [{"action": "påstå", "player_name": "A", "claim": 52,
          "shown": 66, "truth": True}]
    )
    t = match.summarize([rec])["tactics"]
    assert t["a"]["understate_share"] == 1.0
    assert t["a"]["understate_margin"] > 0
    assert t["a"]["bluffs"] == 0


def test_call_precision_uses_dice_not_truth_flag():
    """En synrad har alltid truth=False, så bluffen måste räknas ur tärningarna."""
    bluff = _rec(
        [
            {"action": "påstå", "player_name": "A", "claim": 52,
             "shown": 31, "truth": False},
            {"action": "syna", "player_name": "B", "accepted_claim": 52,
             "claim": 52, "shown": 31, "truth": False, "holder_name": "A"},
        ]
    )
    honest = _rec(
        [
            {"action": "påstå", "player_name": "A", "claim": 52,
             "shown": 52, "truth": True},
            {"action": "syna", "player_name": "B", "accepted_claim": 52,
             "claim": 52, "shown": 52, "truth": False, "holder_name": "A"},
        ]
    )

    t_bluff = match.summarize([bluff])["tactics"]
    assert t_bluff["b"]["call_precision"] == 1.0
    assert t_bluff["a"]["bluffs_revealed"] == 1
    assert t_bluff["a"]["claims_upheld"] == 0.0

    t_honest = match.summarize([honest])["tactics"]
    assert t_honest["b"]["call_precision"] == 0.0
    assert t_honest["a"]["claims_upheld"] == 1.0


def test_a_call_on_a_true_claim_under_the_dice_is_not_a_bluff():
    """31 är sant mot tärningarna 52, alltså förlorade synaren.

    Reglerna dömer på om påståendet ligger över tärningarna, inte på likhet.
    Den som underspelar, eller höjer utan att titta och råkar säga för lågt,
    ska inte räknas som bluffare när påståendet stod sig.
    """
    rec = _rec(
        [
            {"action": "påstå", "player_name": "A", "claim": 31,
             "shown": 52, "truth": True},
            {"action": "syna", "player_name": "B", "accepted_claim": 31,
             "claim": 31, "shown": 52, "truth": False, "holder_name": "A"},
        ]
    )
    t = match.summarize([rec])["tactics"]
    assert t["b"]["call_precision"] == 0.0
    assert t["a"]["bluffs_revealed"] == 0
    assert t["a"]["claims_upheld"] == 1.0


def test_tactics_split_by_match_outcome():
    """Spelsättet ska gå att jämföra mellan vunna och förlorade matcher."""
    won = _rec(
        [{"action": "påstå", "player_name": "A", "claim": 52,
          "shown": 52, "truth": True}],
        winner_role="a",
    )
    lost = _rec(
        [{"action": "påstå", "player_name": "A", "claim": 52,
          "shown": 52, "truth": True}],
        winner_role="b",
    )
    split = match.summarize([won, lost])["tactics_by_outcome"]
    assert set(split) == {"vann", "förlorade"}
    assert split["vann"]["claims"] == 1
    assert split["förlorade"]["claims"] == 1


def test_roll_row_is_not_a_claim():
    """Tärningsraden (kind "roll") bär inget bud och ska inte räknas som påstående."""
    rec = _rec(
        [
            {"kind": "roll", "action": "slag", "player_name": "A",
             "dice": (3, 4), "shown": 43, "claim": None},
            {"kind": "roll", "action": "påstå", "player_name": "A",
             "dice": (3, 4), "shown": 43, "claim": None},
            {"action": "påstå", "player_name": "A", "claim": 43,
             "shown": 43, "truth": True},
        ]
    )
    t = match.summarize([rec])["tactics"]
    assert t["a"]["claims"] == 1


def test_calls_per_claim_normalises_call_count():
    """Antal synar ska gå att jämföra även när spelarna spelar olika många drag."""
    one = _rec(
        [
            {"action": "påstå", "player_name": "A", "claim": 31,
             "shown": 31, "truth": True},
            {"action": "syna", "player_name": "B", "accepted_claim": 31,
             "claim": 31, "shown": 31, "truth": False, "holder_name": "A"},
        ]
    )
    t = match.summarize([one])["tactics"]
    assert t["b"]["calls"] == 1
    assert t["b"]["calls_per_claim"] == 1.0
    # En spelare utan påståenden ska få 0, inte division med noll.
    assert t["a"]["calls_per_claim"] == 0.0


def test_summary_setup_reports_abilities():
    """Uppsättningen ska visa förmågorna och om de var stabila i serien."""
    rec = _rec([])
    summary = match.summarize([rec])
    assert summary["setup"]["player_count"] == 2
    assert summary["setup"]["lives_per_player"] == [3]
    assert summary["setup"]["stable"] is True
    # Bara en förmåga loggad, så nivågrupperingen ska finnas för den.
    assert "caution" in summary["abilities"]


def test_record_carries_what_the_players_thought_of_each_other():
    """Protokollet ska visa spelarnas bild av varandra, inte bara dragen.

    Bilderna byggdes under matchen men sparades bara i sessionens vy. Efter en
    serie fanns de därför inte kvar någonstans, och gick inte att analysera i
    efterhand.
    """
    rec = match.play_match(["axel", "berit", "cecilia", "david"], decide_with_llm=False, read_with_llm=False)
    d = rec.to_dict()

    assert d["reads"], "varje spelare ska ha en bild"
    # Alla bedömer, även Axel med vikten 0: bilden finns i protokollet även om
    # han aldrig använder den.
    assert {v["agent"] for v in d["reads"]} == {"Axel", "Berit", "Cecilia", "David"}
    names = {p["name"] for p in d["players"]}
    fields = {
        "call_rate", "bluff_rate", "predictability",
        "kind", "call_confidence", "bluff_confidence", "bluff_by_band",
        "guessed", "source",
    }
    for view in d["reads"]:
        assert view["agent"] in names
        assert view["role"]
        assert view["profiles"]
        for row in view["profiles"]:
            assert row["opponent"] in names and row["opponent"] != view["agent"]
            # Tomma fält skrivs inte alls, så ``predictability`` kan saknas –
            # det betyder "inte bedömd", inte "medel".
            assert set(row["profile"]) <= fields
            # Okända tal skrivs inte alls, liksom ``predictability``.
            assert {"kind", "source"} <= set(row["profile"])
            for key in ("call_rate", "bluff_rate"):
                if key in row["profile"]:
                    assert 0.0 <= row["profile"][key] <= 1.0
            # Bevisräkningen ligger bredvid profilen, inte inuti den.
            assert "text" not in row.get("evidence", {})
            assert row["evidence"]["decisions"] >= 0
            # Bilder utan underlag sparas inte: de säger inget om motståndaren.
            assert row["profile"]["source"] != "bordet"
            # Klartexten är härledd ur talen och sparas därför inte i loggen.
            assert "text" not in row


def test_a_player_without_reading_logs_no_pictures(monkeypatch):
    monkeypatch.setattr(match, "_new_agents", make_agents)
    assert match.play_match(["a", "b"]).to_dict()["reads"] == []


def test_match_detail_adds_the_text_back_to_the_pictures():
    """Detaljvyn ska kunna visa bilderna i klartext utan att loggen bär orden."""
    rec = match.play_match(["axel", "berit", "cecilia", "david"], decide_with_llm=False, read_with_llm=False)
    detail = match.match_detail(rec.to_dict())

    rows = [row for view in detail["reads"] for row in view["profiles"]]
    assert rows, "detaljvyn ska ha minst en bild"
    for row in rows:
        assert row["text"], "bilden ska ha en klartext"
        assert "text" not in row["profile"]


def test_an_older_record_without_reads_still_opens():
    rec = {"game": 1, "events": [], "player_stats": {}, "winner": "Axel"}
    assert match.match_detail(rec)["reads"] == []


def test_the_two_switches_are_independent(monkeypatch):
    """Draget och bedömningen ska gå att stänga av var för sig."""
    monkeypatch.setattr(match, "LLMClient", lambda: object())

    def player(decide: bool, read: bool):
        return match._new_agents(["cecilia"], decide_with_llm=decide, read_with_llm=read)[0]

    båda = player(True, True)
    assert båda.llm is not None and båda.reader.llm is not None

    bara_bedömning = player(False, True)
    assert bara_bedömning.llm is None, "reglerna ska välja draget"
    assert bara_bedömning.reader.llm is not None, "modellen ska bedöma"

    bara_drag = player(True, False)
    assert bara_drag.llm is not None
    assert bara_drag.reader.llm is None, "bilden ska räknas"

    ingen = player(False, False)
    assert ingen.llm is None and ingen.reader.llm is None


def test_series_hands_the_same_tracker_to_every_match(monkeypatch):
    """Bordets minne ska följa med hela serien, inte byggas om per match."""
    seen: list[object] = []

    def fake_play_match(role_keys, *, tracker=None, game=1, **kwargs):
        seen.append(tracker)
        return f"match {game}"

    monkeypatch.setattr(match, "play_match", fake_play_match)

    list(match.run_matches(["axel", "berit"], 3))
    assert all(t is not None for t in seen), "bordet ska minnas"
    assert len({id(t) for t in seen}) == 1, "samma bord hela serien"


def test_memory_starts_the_match_with_what_the_table_already_knows():
    """En match som får bordets minne börjar med det bordet redan avslöjat."""
    from meier.opponents import OpponentTracker

    tracker = OpponentTracker()
    for _ in range(20):
        tracker.reveal("Berit", was_bluff=True, kind="looked", claim=41)

    rec = match.play_match(
        ["axel", "berit", "cecilia", "david"],
        decide_with_llm=False,
        read_with_llm=False,
        tracker=tracker,
    )
    d = rec.to_dict()
    assert d["memory"] is True
    rows = [p for v in d["reads"] for p in v["profiles"] if p["opponent"] == "Berit"]
    assert rows, "bilden av Berit ska finnas"
    assert all(p["evidence"]["revealed"] >= 20 for p in rows), "minnet ska synas"

    nytt_bord = match.play_match(
        ["axel", "berit", "cecilia", "david"],
        decide_with_llm=False,
        read_with_llm=False,
    )
    fresh = [
        p
        for v in nytt_bord.to_dict()["reads"]
        for p in v["profiles"]
        if p["opponent"] == "Berit"
    ]
    assert all(p["evidence"]["revealed"] < 20 for p in fresh), "ett nytt bord börjar tomt"


class CountingClient:
    """Klient som bara bär räkningen, för förbrukningssumman."""

    def __init__(self, calls=0, model="stub", tokens=0):
        self.calls = calls
        self.model_calls = {model: calls} if calls else {}
        self.total_usage = {
            "prompt_tokens": tokens,
            "completion_tokens": 0,
            "total_tokens": tokens,
        }
        self.config = None


class ReadingClient(CountingClient):
    """Klient som svarar som en bedömare: en giltig bedömning."""

    def __init__(self):
        super().__init__()
        self.model_calls = {}

    def complete(self, system, user, *, json_mode=False):
        self.calls += 1
        self.model_calls["reserv-y"] = self.model_calls.get("reserv-y", 0) + 1
        return (
            '{"estimated_call": 0.3, "estimated_bluff": 0.4, '
            '"estimated_predictability": 0.5, "confidence": 0.9, '
            '"type": "bluffbenägen"}'
        )


def test_usage_counts_the_reader_client():
    class Agent:
        def __init__(self, llm=None, reader=None):
            self.role = Role(key="cecilia", name="Cecilia", description="", style="")
            self.llm = llm
            self.reader = reader

    class Reader:
        def __init__(self, llm):
            self.llm = llm

    agent = Agent(llm=CountingClient(2, "gemini-x", 20), reader=Reader(CountingClient(3, "gemini-x", 30)))
    usage = match._match_usage([agent])

    assert usage["calls"] == 5, "både beslut och bedömning ska räknas"
    assert usage["models"] == {"gemini-x": 5}
    assert usage["total"]["total_tokens"] == 50
    assert usage["by_role"]["cecilia"]["reader_calls"] == 3


def test_a_reading_only_match_reports_its_calls(monkeypatch):
    def readers(role_keys, **kwargs):
        players = []
        for key in role_keys:
            player = make_rule_player(key)
            if player.params.opponent_profiling > 0.0:
                player.reader = OpponentReader(llm=ReadingClient())
            players.append(player)
        return players

    monkeypatch.setattr(match, "_new_agents", readers)
    rec = match.play_match(
        ["axel", "berit", "cecilia", "david", "elsa"],
        game=1,
        decide_with_llm=False,
        read_with_llm=True,
    )
    usage = rec.to_dict()["usage"]

    # Bedömningen är hela LLM-användningen i den här serien, och den ska synas.
    assert usage["calls"] > 0
    assert usage["models"] == {"reserv-y": usage["calls"]}
    assert sum(row["reader_calls"] for row in usage["by_role"].values()) == usage["calls"]
    assert usage["by_role"]["axel"]["reader_calls"] == 0, "Axel läser inte"


class BrokenReadingClient(CountingClient):
    """Läsarklient som inte svarar alls."""

    def complete(self, system, user, *, json_mode=False):
        self.calls += 1
        from meier.llm import LLMError

        raise LLMError("modellen svarade inte")


def test_a_failed_reading_becomes_a_dropout(monkeypatch):
    def readers(role_keys, **kwargs):
        players = []
        for key in role_keys:
            player = make_rule_player(key)
            if player.params.opponent_profiling > 0.0:
                player.reader = OpponentReader(llm=BrokenReadingClient())
            players.append(player)
        return players

    monkeypatch.setattr(match, "_new_agents", readers)
    recs = list(
        match.run_matches(
            ["axel", "berit", "cecilia"], 1, decide_with_llm=False, read_with_llm=True
        )
    )

    # Ingen tyst formel: matchen faller bort och räknas som ett LLM-fel.
    assert len(recs) == 1
    assert recs[0].to_dict().get("failed") is True
    assert recs[0].kind == "llm"


def test_summarize_counts_meier_varv_and_who_declined():
    """Meier-varven ska räknas per serie och per spelare som avstod."""
    stat = {
        "eliminated": False,
        "lives_lost": 0,
        "claims": 1,
        "unseen": 0,
        "bluffs": 0,
        "truths": 1,
        "decisions": 1,
        "raises": 0,
        "passes": 1,
        "calls": 0,
        "calls_won": 0,
        "calls_lost": 0,
    }
    rec = {
        "game": 1,
        "rounds": 2,
        "winner_role": "axel",
        "winner": "Axel",
        "starter": "Axel",
        "players": [
            {"role": "axel", "name": "Axel", "params": None, "uses_llm": False},
            {"role": "berit", "name": "Berit", "params": None, "uses_llm": True},
        ],
        "player_stats": {"Axel": dict(stat), "Berit": dict(stat)},
        "round_rows": [
            {"round": 1, "ended_by": "meier_varv", "declined": ["Berit"], "calls": 0},
            {"round": 2, "ended_by": "syna", "declined": [], "calls": 1, "sista": True},
        ],
        "events": [],
    }
    summary = match.summarize([rec])
    assert summary["meier_varv"] == 1
    assert summary["meier_varv_share"] == 0.5
    assert summary["roles"]["berit"]["meier_declines"] == 1
    assert summary["roles"]["axel"]["meier_declines"] == 0
