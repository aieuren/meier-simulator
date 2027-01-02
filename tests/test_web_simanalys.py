"""Test för simuleringsanalysens vägar: lista, läsa in och fråga."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from meier import analysis, simanalys
from meier.web import app as web_app

NAMNET = "simuleringar-2026-12-11-095713.jsonl"


def _spelare(namn, roll, vinster, taktik="default", slump=False):
    return {
        "roll": roll,
        "namn": namn,
        "slump": slump,
        "params": {"försiktighet": 0.5, "statistiktilltro": 0.5, "oförutsägbarhet": 0.2, "motståndarkoll": 0.0},
        "taktik": taktik,
        "matcher": 3,
        "vinster": vinster,
        "vinst_andel": round(vinster / 3, 4),
        "bluff_andel": 0.25,
        "syn_andel": 0.2,
        "syn_ratt": 0.5,
    }


def _rader() -> list[dict]:
    ut = []
    for nr in (1, 2):
        spelare = [
            _spelare("Axel", "axel", 1),
            _spelare("Slumpen 1", "slump1", 2, taktik="kallhamrad", slump=True),
        ]
        ut.append(
            {
                "typ": "simulering",
                "version": 1,
                "simulering": nr,
                "matcher": 3,
                "liv": 3,
                "avbrutna": 0,
                "bortfall": 0,
                "started_at": 1765447000.0 + nr,
                "finished_at": 1765447010.0 + nr,
                "spelare": spelare,
                "flest_vinster": {"namn": "Slumpen 1", "vinster": 2},
            }
        )
    return ut


def _log_repo(monkeypatch, tmp_path: Path) -> str:
    """En bare-fjärr med en incheckad simuleringsfil, och en klon av den."""
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
    work = tmp_path / "work"
    subprocess.run(["git", "clone", "-q", str(remote), str(work)], check=True)
    subprocess.run(["git", "-C", str(work), "config", "user.name", "t"], check=True)
    subprocess.run(["git", "-C", str(work), "config", "user.email", "t@e"], check=True)
    (work / "simuleringar").mkdir()
    text = "".join(json.dumps(rad) + "\n" for rad in _rader())
    (work / "simuleringar" / NAMNET).write_text(text, encoding="utf-8")
    subprocess.run(["git", "-C", str(work), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(work), "commit", "-q", "-m", "sim"], check=True)
    subprocess.run(["git", "-C", str(work), "push", "-q", "origin", "HEAD"], check=True)

    token = tmp_path / "token"
    token.write_text("dummy\n", encoding="utf-8")
    monkeypatch.setenv("MEIER_LOGS_DIR", str(tmp_path / "clone"))
    monkeypatch.setenv("MEIER_LOGS_REMOTE_URL", str(remote))
    monkeypatch.setenv("MEIER_LOGS_TOKEN_FILE", str(token))
    monkeypatch.setenv("MEIER_LOCAL_LOG_DIR", str(tmp_path / "lokalt"))
    from meier import logrepo

    logrepo.LogRepo().ensure_clone()
    return NAMNET


def _client() -> TestClient:
    web_app._sim_store.clear()
    # Inget att hämta från ett tidigare test: urvalet läses bara in en gång
    # per process.
    web_app._sim_restored = True
    return TestClient(web_app.app)


def test_logs_lists_the_checked_in_runs(monkeypatch, tmp_path):
    _log_repo(monkeypatch, tmp_path)
    client = _client()

    data = client.get("/api/simanalysis/logs").json()

    assert [e["name"] for e in data["logs"]] == [NAMNET]
    assert data["logs"][0]["simulations"] == 2
    assert data["logs"][0]["local"] is False
    # Tiden kommer ur filnamnet, efter prefixet, så raden går att känna igen
    # utan att öppna filen – och den tolkas som UTC.
    assert data["logs"][0]["label"] == "11 december 2026, 09:57:13 (UTC)"
    assert data["logs"][0]["started_at"] is not None
    # Storleken visas i listan, så att en tung körning syns innan man läser in
    # den.
    assert data["logs"][0]["size"] > 0


def test_select_loads_the_run_and_builds_the_tables(monkeypatch, tmp_path):
    _log_repo(monkeypatch, tmp_path)
    client = _client()

    res = client.post("/api/simanalysis/select", json={"names": [NAMNET]})
    assert res.status_code == 200
    assert res.json()["simulations"] == 2

    data = client.get("/api/simanalysis/data").json()
    assert data["table_rows"] == {"simulation": 2, "sim_player": 4}
    assert "2 simuleringar" in data["digest_text"]
    assert "sim_player" in data["schema_text"]
    assert [e["loaded"] for e in client.get("/api/simanalysis/logs").json()["logs"]] == [True]

    # Avmarkera: materialet ska tömmas.
    client.post("/api/simanalysis/select", json={"names": []})
    assert client.get("/api/simanalysis/data").json()["simulations"] == 0


def test_select_rejects_a_name_outside_the_folders(monkeypatch, tmp_path):
    _log_repo(monkeypatch, tmp_path)
    client = _client()

    res = client.post("/api/simanalysis/select", json={"names": ["../rymmer.jsonl"]})

    assert res.status_code == 400
    assert "rymmer" in res.json()["detail"] or "filnamn" in res.json()["detail"].lower()


def test_ask_requires_loaded_material(monkeypatch, tmp_path):
    _log_repo(monkeypatch, tmp_path)
    client = _client()

    res = client.post("/api/simanalysis/ask", json={"question": "Vem vinner?"})

    assert res.status_code == 400
    # Beskedet ska säga vad man gör åt saken, inte bara att det är tomt.
    assert "Markera" in res.json()["detail"]


def test_the_selection_survives_a_restart(monkeypatch, tmp_path):
    """Urvalet ligger i minnet, men sparas, så en omstart inte tömmer det."""
    _log_repo(monkeypatch, tmp_path)
    client = _client()
    client.post("/api/simanalysis/select", json={"names": [NAMNET]})

    # En ny process: minnet töms och flaggan nollställs.
    web_app._sim_store.clear()
    web_app._sim_restored = False

    assert client.get("/api/simanalysis/data").json()["simulations"] == 2
    assert [e["loaded"] for e in client.get("/api/simanalysis/logs").json()["logs"]] == [True]


def test_restore_drops_a_name_that_is_gone(monkeypatch, tmp_path):
    """En fil som tagits bort sedan valet gjordes ska inte stoppa resten."""
    _log_repo(monkeypatch, tmp_path)
    client = _client()
    lokalt = tmp_path / "lokalt"
    lokalt.mkdir(exist_ok=True)
    (lokalt / "last-simanalys.json").write_text(
        json.dumps({"names": ["simuleringar-2026-01-01-000000.jsonl", NAMNET]}),
        encoding="utf-8",
    )
    web_app._sim_store.clear()
    web_app._sim_restored = False

    data = client.get("/api/simanalysis/data").json()

    assert data["sources"] == [NAMNET]
    assert json.loads((lokalt / "last-simanalys.json").read_text(encoding="utf-8")) == {
        "names": [NAMNET]
    }


class _StubLLM:
    last_usage = {"total_tokens": 5}

    def __init__(self, *payloads: str):
        self.payloads = list(payloads)

    def complete(self, system, user, *, json_mode=False):
        return self.payloads.pop(0) if self.payloads else "{}"


def test_ask_answers_from_the_loaded_material(monkeypatch, tmp_path):
    _log_repo(monkeypatch, tmp_path)
    client = _client()
    client.post("/api/simanalysis/select", json={"names": [NAMNET]})

    plan = json.dumps({"queries": [{"table": "sim_player", "metrics": [{"fn": "count"}]}]})
    answer = json.dumps({"answer": "Fyra spelarrader.", "chart": None, "followups": []})
    monkeypatch.setattr(analysis, "_client", lambda: _StubLLM(plan, answer))

    res = client.post("/api/simanalysis/ask", json={"question": "Hur många?"})

    assert res.status_code == 200
    data = res.json()
    assert data["answer"] == "Fyra spelarrader."
    # Frågan kördes mot simtabellerna och gav fyra rader.
    assert data["queries"][0]["matched_rows"] == 4
    assert data["queries"][0]["columns"] == ["count"]
    assert data["queries"][0]["rows"] == [[4]]


def test_a_local_run_is_listed_when_it_is_not_checked_in(monkeypatch, tmp_path):
    """En körning som bara finns lokalt ska gå att analysera ändå."""
    monkeypatch.setenv("MEIER_LOGS_DIR", str(tmp_path / "finns-inte"))
    lokalt = tmp_path / "lokalt"
    lokalt.mkdir()
    text = "".join(json.dumps(rad) + "\n" for rad in _rader())
    (lokalt / NAMNET).write_text(text, encoding="utf-8")
    monkeypatch.setenv("MEIER_LOCAL_LOG_DIR", str(lokalt))
    client = _client()

    data = client.get("/api/simanalysis/logs").json()

    assert [e["name"] for e in data["logs"]] == [NAMNET]
    assert data["logs"][0]["local"] is True
    assert client.post("/api/simanalysis/select", json={"names": [NAMNET]}).json()["simulations"] == 2


def test_query_tool_runs_a_query_without_the_model(monkeypatch, tmp_path):
    """Samma frågespråk som modellen använder, men kört direkt av användaren."""
    _log_repo(monkeypatch, tmp_path)
    client = _client()
    client.post("/api/simanalysis/select", json={"names": [NAMNET]})

    res = client.post(
        "/api/simanalysis/query",
        json={
            "query": {
                "table": "sim_player",
                "where": [{"col": "is_random", "op": "==", "value": True}],
                "group": [{"col": "försiktighet", "bin": 0.1}],
                "metrics": [{"fn": "count"}],
            }
        },
    )

    assert res.status_code == 200
    data = res.json()
    assert data["columns"] == ["försiktighet_bin", "count"]
    # Båda dragningarna har försiktighet 0,5, som är kolumnens största värde och
    # ligger på en kant: det sluter det översta intervallet.
    assert data["rows"] == [["0.4–0.5", 2]]
    assert data["text"].splitlines()[0] == "försiktighet_bin | count"


def test_query_tool_rejects_a_bad_interval(monkeypatch, tmp_path):
    _log_repo(monkeypatch, tmp_path)
    client = _client()
    client.post("/api/simanalysis/select", json={"names": [NAMNET]})

    res = client.post(
        "/api/simanalysis/query",
        json={"query": {"table": "sim_player", "group": [{"col": "försiktighet", "bin": 0}]}},
    )

    assert res.status_code == 400
    assert "positivt tal" in res.json()["detail"]


def test_query_tool_requires_loaded_material(monkeypatch, tmp_path):
    _log_repo(monkeypatch, tmp_path)
    client = _client()

    res = client.post("/api/simanalysis/query", json={"query": {"table": "sim_player"}})

    assert res.status_code == 400
    assert "Markera" in res.json()["detail"]
