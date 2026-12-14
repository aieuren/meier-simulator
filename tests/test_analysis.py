"""Tester för analysmodulen och analys-API:t (utan riktiga LLM-anrop)."""

from __future__ import annotations

import json
import os

import pytest
from fastapi.testclient import TestClient

from meier import analysis, match, query, tables
from meier.web import app as web_app
from tests.test_match import make_agents


@pytest.fixture(autouse=True)
def _scripted_agents(monkeypatch):
    # Bara den här modulens tester ska spela med manuset.
    monkeypatch.setattr(match, "_new_agents", make_agents)


def _records(n: int = 3) -> list[dict]:
    return [match.play_match(["a", "b"], game=g + 1).to_dict() for g in range(n)]


def _sources(n: int = 3, name: str = "test.jsonl") -> dict[str, list[dict]]:
    return {name: _records(n)}


def _tables(n: int = 3) -> dict[str, list[dict]]:
    return tables.build(_records(n), source="test.jsonl")


# -- analysis.py ------------------------------------------------------------


def test_parse_jsonl_skips_invalid_lines():
    rec = _records(1)[0]
    text = json.dumps(rec) + "\n" + "inte json\n" + json.dumps({"foo": 1}) + "\n"
    records, skipped = analysis.parse_jsonl_text(text)
    assert len(records) == 1
    assert skipped == 2


def test_build_digest_has_expected_keys():
    """Översikten ska bära materialet, tabellerna och hela datamodellen."""
    digest = analysis.build_digest(_sources(3))
    assert digest["games"] == 3
    for key in ("roles", "modes", "table_rows", "schema", "call_outcomes"):
        assert key in digest
    # Datamodellen är det modellen frågar mot, så den ska följa med.
    assert set(digest["schema"]) == {"match", "player_match", "action", "round", "read"}
    assert digest["table_rows"]["action"] > 0
    assert set(digest["table_rows"]) == set(digest["schema"])


def test_digest_text_has_overview_and_datamodel():
    digest = analysis.build_digest(_sources(2))
    text = analysis.render_digest_text(digest)
    assert "MATERIAL" in text
    assert "2 spelade matcher" in text
    assert "PER ROLL" in text
    assert "DATAMODELL" in text
    # Varje tabell och kolumn ska gå att läsa sig till i texten.
    assert "read – en rad per bedömare" in text
    assert "predictability_error" in text
    assert "VAD SOM INTE FINNS I TABELLERNA" in text


def test_digest_counts_failed_matches_separately():
    good = _records(1)[0]
    failed = {
        "schema": "meier-match",
        "version": 3,
        "game": 2,
        "failed": True,
        "kind": "llm",
        "error": "503",
    }
    digest = analysis.build_digest({"x.jsonl": [good, failed]})
    assert digest["games"] == 1
    assert digest["attempted"] == 2
    assert digest["failed"] == 1


def test_store_accumulates_and_removes():
    store = analysis.AnalysisStore()
    rec = json.dumps(_records(1)[0])
    assert store.add_text("a.jsonl", rec + "\n") == 1
    assert store.add_text("b.jsonl", rec + "\n") == 1
    info = store.info()
    assert info["games"] == 2
    assert info["sources"] == ["a.jsonl", "b.jsonl"]
    assert store.remove("a.jsonl") is True
    assert store.remove("a.jsonl") is False
    assert store.info()["sources"] == ["b.jsonl"]
    store.clear()
    assert store.info()["games"] == 0


class _StubLLM:
    """Svarar med de meddelanden den får, i tur och ordning.

    Analysen frågar modellen två gånger: först vilka frågor som ska köras,
    sedan svaret utifrån resultaten. Stubben gör det möjligt att pröva hela
    flödet utan nätverk.
    """

    last_usage = {"total_tokens": 7}

    def __init__(self, *payloads: str):
        self.payloads = list(payloads)
        self.users: list[str] = []

    def complete(self, system, user, *, json_mode=False):
        self.users.append(user)
        if not self.payloads:
            return "{}"
        return self.payloads.pop(0)


def _ask(question: str, *payloads: str, n: int = 2):
    return analysis.ask(
        _tables(n),
        analysis.build_digest(_sources(n)),
        question,
        client=_StubLLM(*payloads),
    )


def test_ask_parses_answer_and_chart():
    answer = json.dumps(
        {
            "answer": "Svar",
            "chart": {"type": "bar", "labels": ["a"], "values": [1]},
            "followups": ["F1", "F2"],
            "cannot_answer": "Enskilda tärningsslag saknas.",
        }
    )
    result = _ask("Vem bluffar mest?", json.dumps({"queries": []}), answer)
    assert result["answer"] == "Svar"
    assert result["chart"]["type"] == "bar"
    assert result["followups"] == ["F1", "F2"]
    assert result["cannot_answer"] == "Enskilda tärningsslag saknas."


def test_ask_runs_the_queries_the_model_asks_for():
    """Siffrorna ska komma från frågorna mot tabellerna, inte från modellen."""
    spec = {
        "table": "action",
        "group": ["action"],
        "metrics": [{"fn": "count"}],
    }
    answer = json.dumps({"answer": "Synar vanligast.", "chart": None, "followups": []})
    result = _ask(
        "Vilket drag är vanligast?",
        json.dumps({"queries": [spec]}),
        answer,
        n=2,
    )
    assert len(result["queries"]) == 1
    executed = result["queries"][0]
    assert executed["columns"] == ["action", "count"]
    assert executed["rows"], "frågan ska ge rader"
    assert sum(value for _, value in executed["rows"]) == executed["matched_rows"]


def test_ask_retries_once_when_a_query_fails():
    """Ett fel kolumnnamn ska rättas i en andra omgång, inte bli ett tomt svar."""
    bad = {"table": "action", "group": ["finns_inte"], "metrics": [{"fn": "count"}]}
    good = {"table": "action", "group": ["action"], "metrics": [{"fn": "count"}]}
    answer = json.dumps({"answer": "ok", "chart": None, "followups": []})
    llm = _StubLLM(
        json.dumps({"queries": [bad]}),
        json.dumps({"queries": [good]}),
        answer,
    )
    result = analysis.ask(
        _tables(1), analysis.build_digest(_sources(1)), "?", client=llm
    )
    assert [q.get("error") is not None for q in result["queries"]] == [True, False]
    # Felet ska ha visats för modellen i den andra omgången.
    assert "finns_inte" in llm.users[1]
    assert result["answer"] == "ok"


def test_ask_passes_the_error_text_to_the_model():
    bad = {"table": "action", "where": [{"col": "nope", "op": "==", "value": 1}]}
    answer = json.dumps({"answer": "x"})
    result = _ask("?", json.dumps({"queries": [bad]}), json.dumps({"queries": []}), answer, n=1)
    error = result["queries"][0]["error"]
    assert "nope" in error
    # Felmeddelandet ska peka på vad som går att använda i stället.
    assert "action" in error


def test_ask_cannot_answer_defaults_to_none():
    assert (
        _ask("?", json.dumps({"queries": []}), json.dumps({"answer": "x"}), n=1)[
            "cannot_answer"
        ]
        is None
    )
    blank = json.dumps({"answer": "x", "cannot_answer": "   "})
    assert (
        _ask("?", json.dumps({"queries": []}), blank, n=1)["cannot_answer"] is None
    )


def test_ask_reports_what_the_tables_cannot_answer():
    """Saknar materialet en uppgift ska modellen få säga det, med skälet kvar."""
    plan = json.dumps(
        {"queries": [], "cannot": "Tabellerna saknar modellernas motiveringar."}
    )
    assert (
        _ask("Varför synade Berit?", plan, json.dumps({"answer": "x"}), n=1)[
            "cannot_answer"
        ]
        == "Tabellerna saknar modellernas motiveringar."
    )


def test_ask_filters_bad_chart_and_non_json():
    bad = json.dumps({"answer": "x", "chart": {"type": "pie"}, "followups": "nej"})
    result = _ask("?", json.dumps({"queries": []}), bad, n=1)
    assert result["chart"] is None
    assert result["followups"] == []

    raw = _ask("?", json.dumps({"queries": []}), "inte json alls", n=1)
    assert raw["answer"] == "inte json alls"
    assert raw["chart"] is None


def test_ask_unwraps_an_answer_that_is_a_json_object():
    """Modellen kan lägga hela svaret i ett kodstaket inuti ``answer``."""
    inre = {
        "answer": "Default vinner oftast.",
        "chart": {"type": "bar", "labels": ["default"], "values": [3]},
        "followups": ["Hur säkert är det?"],
    }
    yttre = {
        "answer": "```json\n" + json.dumps(inre) + "\n```",
        "chart": None,
        "followups": [],
    }
    result = _ask("?", json.dumps({"queries": []}), json.dumps(yttre))

    assert result["answer"] == "Default vinner oftast."
    assert result["chart"]["values"] == [3]
    assert result["followups"] == ["Hur säkert är det?"]


def test_ask_keeps_a_fenced_answer_that_is_only_text():
    """Ett kodstaket med vanlig text ska stå kvar som det är."""
    answer = json.dumps({"answer": "```\nDefault vinner.\n```"})
    result = _ask("?", json.dumps({"queries": []}), answer)

    assert result["answer"].startswith("```")


def test_ask_survives_a_plan_that_is_not_json():
    answer = json.dumps({"answer": "utan frågor", "chart": None})
    result = _ask("?", "inte json", answer, n=1)
    assert result["queries"] == []
    assert result["answer"] == "utan frågor"


def test_ask_rejects_empty_question():
    import pytest

    with pytest.raises(ValueError):
        _ask("   ", "{}", n=1)


# -- Web-API ----------------------------------------------------------------


def _log_repo(monkeypatch, tmp_path, games: int = 2) -> str:
    """Sätt upp ett lokalt loggrepo med en incheckad logg. Returnerar filnamnet."""
    import subprocess

    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
    work = tmp_path / "work"
    subprocess.run(["git", "clone", "-q", str(remote), str(work)], check=True)
    subprocess.run(["git", "-C", str(work), "config", "user.name", "t"], check=True)
    subprocess.run(["git", "-C", str(work), "config", "user.email", "t@e"], check=True)
    name = "2026-01-01-120000.jsonl"
    text = "".join(json.dumps(rec) + "\n" for rec in _records(games))
    (work / "matchserier").mkdir()
    (work / "matchserier" / name).write_text(text, encoding="utf-8")
    subprocess.run(["git", "-C", str(work), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(work), "commit", "-q", "-m", "logg"], check=True)
    subprocess.run(["git", "-C", str(work), "push", "-q", "origin", "HEAD"], check=True)

    token = tmp_path / "token"
    token.write_text("dummy\n", encoding="utf-8")
    monkeypatch.setenv("MEIER_LOGS_DIR", str(tmp_path / "clone"))
    monkeypatch.setenv("MEIER_LOGS_REMOTE_URL", str(remote))
    monkeypatch.setenv("MEIER_LOGS_TOKEN_FILE", str(token))
    # Klona in i testets katalog.
    from meier import logrepo

    logrepo.LogRepo().ensure_clone()
    return name


def test_analysis_lists_logs_from_repo(monkeypatch, tmp_path):
    name = _log_repo(monkeypatch, tmp_path, games=2)
    # Tom lokal katalog, så bara loggre pets fil räknas upp.
    monkeypatch.setenv("MEIER_LOCAL_LOG_DIR", str(tmp_path / "lokalt"))
    client = TestClient(web_app.app)
    web_app._store.clear()
    data = client.get("/api/analysis/logs").json()
    assert data["ready"] is True
    assert [e["name"] for e in data["logs"]] == [name]
    assert data["logs"][0]["games"] == 2
    # Tiden skickas som epoch så att gränssnittet kan formatera den i bedömarens
    # tidszon i stället för att visa serverns (ofta UTC) klockslag.
    assert data["logs"][0]["started_at"] == 1767268800.0
    assert data["logs"][0]["label"] == "1 januari 2026, 12:00:00 (UTC)"
    assert data["logs"][0]["loaded"] is False
    # Storleken ska följa med, så att fliken kan visa den i listan utan att
    # först öppna filen. En logg över 90 MB checkas inte in, och det syns bara
    # på storleken.
    assert data["logs"][0]["size"] > 0


def test_analysis_select_loads_and_unloads(monkeypatch, tmp_path):
    name = _log_repo(monkeypatch, tmp_path, games=2)
    client = TestClient(web_app.app)
    web_app._store.clear()

    res = client.post("/api/analysis/select", json={"names": [name]})
    assert res.status_code == 200
    assert res.json()["games"] == 2

    logs = client.get("/api/analysis/logs").json()["logs"]
    assert logs[0]["loaded"] is True

    data = client.get("/api/analysis/data").json()
    assert data["games"] == 2
    assert name in data["sources"]
    assert data["digest_text"]

    # Att avmarkera loggen tar bort den ur materialet igen.
    assert client.post("/api/analysis/select", json={"names": []}).json()["games"] == 0


def test_analysis_select_rejects_unknown_name(monkeypatch, tmp_path):
    _log_repo(monkeypatch, tmp_path, games=1)
    client = TestClient(web_app.app)
    web_app._store.clear()

    bad = client.post("/api/analysis/select", json={"names": ["../x.jsonl"]})
    assert bad.status_code == 404
    missing = client.post("/api/analysis/select", json={"names": ["saknas.jsonl"]})
    assert missing.status_code == 404


def test_analysis_logs_without_repo(monkeypatch, tmp_path):
    """Utan loggrepo listas ändå lokala serier, och ready är True."""
    monkeypatch.setenv("MEIER_LOGS_DIR", str(tmp_path / "finns-inte"))
    monkeypatch.setenv("MEIER_LOCAL_LOG_DIR", str(tmp_path / "lokalt"))
    client = TestClient(web_app.app)
    data = client.get("/api/analysis/logs").json()
    assert data["ready"] is True
    assert data["logs"] == []


def test_analysis_logs_without_repo_but_with_local_series(monkeypatch, tmp_path):
    """En lokal serie ska synas även när loggrepet inte finns alls.

    Detta var hela poängen: serien ska gå att analysera utan git-incheckning.
    """
    local = tmp_path / "lokalt"
    local.mkdir()
    name = "2026-01-01-120000.jsonl"
    (local / name).write_text(json.dumps(_records(1)[0]) + "\n", encoding="utf-8")
    monkeypatch.setenv("MEIER_LOGS_DIR", str(tmp_path / "finns-inte"))
    monkeypatch.setenv("MEIER_LOCAL_LOG_DIR", str(local))
    client = TestClient(web_app.app)
    web_app._store.clear()

    data = client.get("/api/analysis/logs").json()
    assert data["ready"] is True
    assert [e["name"] for e in data["logs"]] == [name]
    assert data["logs"][0]["local"] is True

    res = client.post("/api/analysis/select", json={"names": [name]})
    assert res.status_code == 200
    assert res.json()["games"] == 1


def test_analysis_ask_requires_data(monkeypatch):
    client = TestClient(web_app.app)
    web_app._store.clear()
    res = client.post("/api/analysis/ask", json={"question": "Hej?"})
    assert res.status_code == 400


def test_analysis_ask_uses_llm(monkeypatch):
    monkeypatch.setattr(match, "_new_agents", make_agents)
    client = TestClient(web_app.app)
    web_app._store.clear()
    web_app._store.add_text("x.jsonl", json.dumps(_records(1)[0]) + "\n")

    payload = json.dumps({"answer": "42", "chart": None, "followups": []})
    plan = json.dumps({"queries": []})
    monkeypatch.setattr(analysis, "_client", lambda: _StubLLM(plan, payload))

    res = client.post("/api/analysis/ask", json={"question": "Vem vinner?"})
    assert res.status_code == 200
    assert res.json()["answer"] == "42"


# -- Detaljvy: match → omgång → händelse -------------------------------------


def test_group_rounds_splits_on_round_number():
    rec = _records(1)[0]
    rounds = match.group_rounds(rec["events"])
    assert len(rounds) == rec["rounds"]
    # Alla händelser ska hamna i exakt en omgång, i loggordning.
    assert sum(len(r["events"]) for r in rounds) == len(rec["events"])
    assert [r["round"] for r in rounds] == list(range(1, rec["rounds"] + 1))


def test_group_rounds_counts_rolls_and_lives():
    rec = _records(1)[0]
    rounds = match.group_rounds(rec["events"])
    for bucket in rounds:
        kinds = [e["kind"] for e in bucket["events"]]
        assert bucket["rolls"] == kinds.count("roll")
        lost = sum(e.get("lives_lost") or 0 for e in bucket["events"])
        assert bucket["lives_lost"] == lost
        for name in bucket["losers"]:
            assert any(
                e.get("player_name") == name and e["kind"] == "life"
                for e in bucket["events"]
            )


def test_claim_truth_matches_dice_not_log_flag():
    """Loggens truth är False på syn- och skickarader, men budet kan vara sant."""
    # 64 slaget mot tärningarna 64: budet är sant, även på en synrad.
    assert match.claim_truth({"claim": 64, "dice": [6, 4]}) is True
    assert match.claim_truth({"claim": 65, "dice": [6, 4]}) is False
    # Mejer (21) är högst och sant bara när tärningarna visar just 21.
    assert match.claim_truth({"claim": 21, "dice": [1, 2]}) is True
    assert match.claim_truth({"claim": 21, "dice": [2, 2]}) is False
    # Utan bud finns inget att döma.
    assert match.claim_truth({"claim": None, "dice": [6, 4]}) is None
    assert match.claim_truth({"claim": 64, "dice": None}) is None


def test_match_detail_marks_claim_truth_on_call_events():
    rec = _records(1)[0]
    detail = match.match_detail(rec)
    calls = [
        e
        for bucket in detail["rounds_list"]
        for e in bucket["events"]
        if e["action"] == "syna" and e.get("claim_name")
    ]
    assert calls, "matchen ska innehålla minst en syn"
    for e in calls:
        assert isinstance(e["claim_truth"], bool)


def test_group_rounds_tracks_final_dice_after_reroll():
    """Ett slag mitt i omgången byter tärningar. Rubriken ska visa båda."""
    events = [
        {"kind": "roll", "round": 1, "shown_name": "43", "dice": [3, 4]},
        {"kind": "action", "round": 1, "action": "påstå", "shown_name": "43"},
        {"kind": "roll", "round": 1, "shown_name": "64", "dice": [6, 4]},
        {"kind": "action", "round": 1, "action": "påstå", "shown_name": "64"},
    ]
    [bucket] = match.group_rounds(events)
    assert bucket["shown"] == "43"
    assert bucket["final_shown"] == "64"
    assert bucket["rolls"] == 2


def test_match_detail_has_rounds_and_summary():
    rec = _records(2)[1]
    detail = match.match_detail(rec)
    assert detail["game"] == rec["game"]
    assert detail["winner"] == rec["winner"]
    assert detail["rounds"] == rec["rounds"]
    assert detail["events"] == len(rec["events"])
    assert len(detail["rounds_list"]) == rec["rounds"]
    assert all("events" in r for r in detail["rounds_list"])
    # Omgångarna bär händelserna, så listan ska inte ligga med en gång till.
    assert "events_list" not in detail


def test_match_brief_merges_player_stats():
    rec = _records(1)[0]
    brief = match.match_brief(rec["game"], rec)
    assert brief["events"] == len(rec["events"])
    by_name = {p["name"]: p for p in brief["players"]}
    for entry in rec["players"]:
        assert by_name[entry["name"]]["role"] == entry["role"]
    # Statistiken ska följa med, så att listan kan visa bluff och syn.
    assert any(p.get("decisions") for p in brief["players"])


def _loaded_client(monkeypatch, tmp_path) -> TestClient:
    name = _log_repo(monkeypatch, tmp_path, games=3)
    client = TestClient(web_app.app)
    web_app._store.clear()
    client.post("/api/analysis/select", json={"names": [name]})
    return client


def test_analysis_matches_lists_without_events(monkeypatch, tmp_path):
    client = _loaded_client(monkeypatch, tmp_path)
    source = web_app._store.sources()[0]
    data = client.get("/api/analysis/matches", params={"source": source}).json()
    assert data["source"] == source
    assert data["games"] == 3
    assert [m["game"] for m in data["matches"]] == [1, 2, 3]
    for m in data["matches"]:
        assert m["events"] > 0
        assert "rounds_list" not in m


def test_analysis_match_returns_rounds(monkeypatch, tmp_path):
    client = _loaded_client(monkeypatch, tmp_path)
    source = web_app._store.sources()[0]
    rec = client.get(
        "/api/analysis/match", params={"source": source, "game": 2}
    ).json()["match"]
    assert rec["game"] == 2
    assert len(rec["rounds_list"]) == rec["rounds"]
    first = rec["rounds_list"][0]
    assert first["events"]
    assert first["events"][0]["round"] == first["round"]


def test_analysis_match_unknown_game_is_404(monkeypatch, tmp_path):
    client = _loaded_client(monkeypatch, tmp_path)
    source = web_app._store.sources()[0]
    res = client.get("/api/analysis/match", params={"source": source, "game": 99})
    assert res.status_code == 404


def test_analysis_matches_unknown_source_is_404(monkeypatch, tmp_path):
    client = _loaded_client(monkeypatch, tmp_path)
    res = client.get("/api/analysis/matches", params={"source": "finns-inte.jsonl"})
    assert res.status_code == 404


def test_analysis_detail_reads_disk_when_not_loaded(monkeypatch, tmp_path):
    """Efter omstart är butiken tom, men detaljvyn ska ändå fungera."""
    name = _log_repo(monkeypatch, tmp_path, games=2)
    client = TestClient(web_app.app)
    web_app._store.clear()
    res = client.get("/api/analysis/matches", params={"source": name})
    assert res.status_code == 200
    assert res.json()["games"] == 2


def test_analysis_skips_logs_from_an_older_protocol(monkeypatch, tmp_path):
    """En logg i en äldre protokollversion visas inte som läsbar någonstans.

    Den listas med 0 matcher, går inte att öppna i detaljvyn och läses inte in
    i analysen. Det är bättre än att visa halva matcher som ser kompletta ut.
    """
    name = _log_repo(monkeypatch, tmp_path, games=2)
    # Servern läser klonen, inte arbetskatalogen.
    path = tmp_path / "clone" / "matchserier" / name
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        rec["version"] = 2
        lines.append(json.dumps(rec))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    monkeypatch.setenv("MEIER_LOCAL_LOG_DIR", str(tmp_path / "lokalt"))
    client = TestClient(web_app.app)
    web_app._store.clear()

    listing = client.get("/api/analysis/logs").json()["logs"]
    assert [e["games"] for e in listing if e["name"] == name] == [0]
    res = client.get("/api/analysis/matches", params={"source": name})
    assert res.status_code == 404
    assert client.post("/api/analysis/select", json={"names": [name]}).json()["games"] == 0


def test_analysis_delete_removes_the_log_from_the_repo(monkeypatch, tmp_path):
    """Borttagningen ska nå fjärren: filen bort ur git, inte bara ur vyn."""
    import subprocess

    name = _log_repo(monkeypatch, tmp_path, games=2)
    monkeypatch.setenv("MEIER_LOCAL_LOG_DIR", str(tmp_path / "lokalt"))
    client = TestClient(web_app.app)
    web_app._store.clear()
    client.post("/api/analysis/select", json={"names": [name]})

    res = client.post("/api/analysis/delete", json={"names": [name]})

    assert res.status_code == 200
    data = res.json()
    assert data["deleted"] == [name]
    assert data["in_repo"] == [name]
    assert data["local"] == []
    assert "pushat" in data["status"].lower()
    # Loggen ska också vara borta ur analysmaterialet.
    assert data["games"] == 0

    assert not (tmp_path / "clone" / "matchserier" / name).exists()
    names = subprocess.run(
        ["git", "--git-dir", str(tmp_path / "remote.git"), "ls-tree", "-r",
         "--name-only", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout
    assert f"matchserier/{name}" not in names
    assert client.get("/api/analysis/logs").json()["logs"] == []


def test_analysis_delete_removes_a_local_series(monkeypatch, tmp_path):
    local = tmp_path / "lokalt"
    local.mkdir()
    name = "2026-01-01-120000.jsonl"
    (local / name).write_text(json.dumps(_records(1)[0]) + "\n", encoding="utf-8")
    monkeypatch.setenv("MEIER_LOGS_DIR", str(tmp_path / "finns-inte"))
    monkeypatch.setenv("MEIER_LOCAL_LOG_DIR", str(local))
    client = TestClient(web_app.app)
    web_app._store.clear()
    client.post("/api/analysis/select", json={"names": [name]})

    res = client.post("/api/analysis/delete", json={"names": [name]})

    assert res.status_code == 200
    data = res.json()
    assert data["local"] == [name]
    assert data["in_repo"] == []
    assert data["games"] == 0
    assert not (local / name).exists()


def test_analysis_delete_rejects_bad_and_missing_names(monkeypatch, tmp_path):
    _log_repo(monkeypatch, tmp_path, games=1)
    monkeypatch.setenv("MEIER_LOCAL_LOG_DIR", str(tmp_path / "lokalt"))
    client = TestClient(web_app.app)

    assert client.post("/api/analysis/delete", json={"names": []}).status_code == 400
    # Sökvägar utanför klonen ska aldrig nå git.
    assert client.post(
        "/api/analysis/delete", json={"names": ["../x.jsonl"]}
    ).status_code == 400
    assert client.post(
        "/api/analysis/delete", json={"names": ["saknas.jsonl"]}
    ).status_code == 404


def test_analysis_delete_releases_the_last_series_pointer(monkeypatch, tmp_path):
    """Raderas serien som Matchserie-fliken pekar på ska pekfilen släppas."""
    local = tmp_path / "lokalt"
    local.mkdir()
    name = "2026-01-01-120000.jsonl"
    (local / name).write_text(json.dumps(_records(1)[0]) + "\n", encoding="utf-8")
    monkeypatch.setenv("MEIER_LOGS_DIR", str(tmp_path / "finns-inte"))
    monkeypatch.setenv("MEIER_LOCAL_LOG_DIR", str(local))
    web_app._current_match_file = local / name
    web_app._remember_series(local / name, 1)
    client = TestClient(web_app.app)

    res = client.post("/api/analysis/delete", json={"names": [name]})

    assert res.status_code == 200
    assert web_app._current_match_file.name != name
    assert not web_app._last_series_path().exists()


def test_analysis_lists_the_newest_series_first(monkeypatch, tmp_path):
    """Ordningen ska komma ur seriens tid i namnet, inte ur filens mtime.

    En logg som hämtas med git pull får mtime när den checkas ut, så
    mtime-ordning kastar om historiken: en gammal serie kunde hamna över en ny.
    Etiketten visar namnets tid, och listan ska följa samma tid.
    """
    local = tmp_path / "lokalt"
    local.mkdir()
    older = local / "2026-01-01-100000.jsonl"
    newer = local / "2026-01-02-090000.jsonl"
    for path in (older, newer):
        path.write_text(json.dumps(_records(1)[0]) + "\n", encoding="utf-8")
    # Den äldre serien får nyast mtime, som efter en utcheckning ur git.
    os.utime(older, (2_000_000_000, 2_000_000_000))
    os.utime(newer, (1_000_000_000, 1_000_000_000))
    monkeypatch.setenv("MEIER_LOGS_DIR", str(tmp_path / "finns-inte"))
    monkeypatch.setenv("MEIER_LOCAL_LOG_DIR", str(local))
    client = TestClient(web_app.app)
    web_app._store.clear()

    names = [e["name"] for e in client.get("/api/analysis/logs").json()["logs"]]
    assert names == [newer.name, older.name]


def test_analysis_lists_repo_and_local_series_in_one_order(monkeypatch, tmp_path):
    """De incheckade och de lokala loggarna ska blandas i samma tidsordning."""
    repo_name = _log_repo(monkeypatch, tmp_path, games=1)  # 2026-01-01-120000
    local = tmp_path / "lokalt"
    local.mkdir()
    newer = "2026-01-03-080000.jsonl"
    older = "2025-12-31-235900.jsonl"
    for name in (newer, older):
        (local / name).write_text(json.dumps(_records(1)[0]) + "\n", encoding="utf-8")
    monkeypatch.setenv("MEIER_LOCAL_LOG_DIR", str(local))
    client = TestClient(web_app.app)
    web_app._store.clear()

    names = [e["name"] for e in client.get("/api/analysis/logs").json()["logs"]]
    assert names == [newer, repo_name, older]
