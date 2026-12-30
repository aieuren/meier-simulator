"""Test för simulerings-API:t (utan LLM-anrop).

Jobbet går i en bakgrundstråd, så testet väntar tills det är klart och
kontrollerar sedan raderna, filen på disk och nedladdningen. Simuleringen
checkas inte in i loggrepet; filen ligger i den lokala katalogen. Bordet är
standardbordet om inget annat skickas, och spelarvalet i fliken Spelarna styr
inte simuleringen.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from meier import simulering
from meier.web import app as web_app


def _git(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
    )


def _client(monkeypatch, *, push: bool = False) -> TestClient:
    monkeypatch.setenv("MEIER_LOCAL_LOG_DIR", tempfile.mkdtemp(prefix="meier-sim-"))
    monkeypatch.setenv("MEIER_LOGS_PUSH", "1" if push else "0")
    # Varje test börjar utan jobb i minnet, så pekfilen och filen avgör.
    monkeypatch.setattr(web_app, "_sim_job", None)
    return TestClient(web_app.app)


@pytest.fixture
def log_repo(tmp_path, monkeypatch) -> Path:
    """Ett bare-repo som fjärr, så incheckningen kan köras utan nätverk."""
    remote = tmp_path / "remote.git"
    _git("init", "--bare", "-q", str(remote))
    work = tmp_path / "work"
    _git("clone", "-q", str(remote), str(work))
    _git("config", "user.name", "Test", cwd=work)
    _git("config", "user.email", "test@example.com", cwd=work)
    (work / "README.md").write_text("loggrepo\n", encoding="utf-8")
    _git("add", "README.md", cwd=work)
    _git("commit", "-q", "-m", "init", cwd=work)
    _git("push", "-q", "origin", "HEAD", cwd=work)

    token = tmp_path / "token"
    token.write_text("dummy-token\n", encoding="utf-8")
    monkeypatch.setenv("MEIER_LOGS_DIR", str(tmp_path / "clone"))
    monkeypatch.setenv("MEIER_LOGS_REMOTE_URL", str(remote))
    monkeypatch.setenv("MEIER_LOGS_TOKEN_FILE", str(token))
    return remote


def _wait_done(client: TestClient, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        data = client.get("/api/sim/status").json()
        if not data["running"]:
            return data
        time.sleep(0.05)
    raise AssertionError("simuleringen blev inte klar i tid")


def _fil(data: dict) -> Path:
    return Path(os.environ["MEIER_LOCAL_LOG_DIR"]) / data["file"]


def test_run_simulations_and_read_rows(monkeypatch):
    client = _client(monkeypatch)
    start = client.post("/api/sim/run", json={"simulations": 2, "matches": 2})
    assert start.status_code == 200
    assert start.json()["running"] is True

    data = _wait_done(client)
    assert data["error"] is None
    assert data["done"] == 2
    assert data["count"] == 2
    assert len(data["rows"]) == 2

    row = data["rows"][0]
    assert row["simulering"] == 1
    assert row["matcher"] == 2
    assert [s["roll"] for s in row["spelare"]] == simulering.bordet()
    assert all(s["taktik"] for s in row["spelare"])
    assert "totals" not in data

    # En rad per simulering i filen, och inget mer.
    rader = [
        json.loads(ln)
        for ln in _fil(data).read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    assert [r["simulering"] for r in rader] == [1, 2]


def test_the_chosen_board_plays(monkeypatch):
    """Ett bord som skickas med spelar i stället för standardbordet."""
    client = _client(monkeypatch)
    res = client.post(
        "/api/sim/run",
        json={"simulations": 1, "matches": 1, "roles": ["berit", "cecilia"]},
    )
    assert res.status_code == 200

    data = _wait_done(client)
    assert [s["roll"] for s in data["rows"][0]["spelare"]] == ["berit", "cecilia"]


def test_a_run_longer_than_the_budget_is_rejected(monkeypatch):
    """Taket gäller matcherna, inte simuleringarna: 200 × 2000 är 400 000."""
    client = _client(monkeypatch)
    res = client.post("/api/sim/run", json={"simulations": 200, "matches": 2000})
    assert res.status_code == 400
    assert "25 000" in res.json()["detail"]
    assert "400 000" in res.json()["detail"]
    assert web_app._sim_job is None


def test_the_budget_holds_a_quarter_of_an_hour():
    """Taket är satt efter körtiden: 20 000 matcher tog tio minuter i dag.

    En match kostar ungefär 30 ms utan LLM, alltså ryms en kvart med marginal,
    och det som inte ryms avvisas. Siffrorna är tak, inte mätvärden i spelet.
    """
    assert 200 * 100 <= web_app.MAX_SIM_MATCHES  # 20 000 matcher, tio minuter
    assert 5 * 20 <= web_app.MAX_SIM_MATCHES  # standardvalet
    assert 200 * 2000 > web_app.MAX_SIM_MATCHES


def test_status_can_return_only_the_new_rows(monkeypatch):
    """Pollningen frågar efter det som är nytt, inte hela filen varje gång."""
    client = _client(monkeypatch)
    client.post("/api/sim/run", json={"simulations": 3, "matches": 1})
    data = _wait_done(client)
    assert data["done"] == 3

    ny = client.get("/api/sim/status", params={"från": 2}).json()
    assert ny["done"] == 3
    assert [r["simulering"] for r in ny["rows"]] == [3]
    assert ny["matches"] == 1  # läses ur första raden, inte ur urvalet

    allt = client.get("/api/sim/status", params={"från": 0}).json()
    assert [r["simulering"] for r in allt["rows"]] == [1, 2, 3]

    # Samma sak efter en omstart, när raderna läses tillbaka ur filen.
    monkeypatch.setattr(web_app, "_sim_job", None)
    ur_filen = client.get("/api/sim/status", params={"från": 1}).json()
    assert ur_filen["restored"] is True
    assert [r["simulering"] for r in ur_filen["rows"]] == [2, 3]


def test_bord_endpoint_gives_the_standard_board(monkeypatch):
    """Gränssnittet bygger krysslistan ur samma svar, med standardbordet förvalt."""
    client = _client(monkeypatch)
    data = client.get("/api/sim/bord").json()

    assert data["bord"] == simulering.bordet()
    assert data["min"] == 2
    assert set(data["bord"]) <= set(data["all"])
    assert "cecilia" in data["all"]


def test_unknown_role_is_rejected(monkeypatch):
    client = _client(monkeypatch)
    res = client.post(
        "/api/sim/run",
        json={"simulations": 1, "matches": 1, "roles": ["berit", "nobody"]},
    )
    assert res.status_code == 400
    assert "nobody" in res.json()["detail"]


def test_one_player_is_rejected(monkeypatch):
    client = _client(monkeypatch)
    res = client.post(
        "/api/sim/run",
        json={"simulations": 1, "matches": 1, "roles": ["berit"]},
    )
    assert res.status_code == 400
    assert web_app._sim_job is None


def test_status_after_restart_reads_the_file(monkeypatch):
    client = _client(monkeypatch)
    client.post("/api/sim/run", json={"simulations": 1, "matches": 2})
    data = _wait_done(client)

    # Ny process: inget jobb i minnet, bara pekfilen och raderna på disk.
    monkeypatch.setattr(web_app, "_sim_job", None)
    data2 = client.get("/api/sim/status").json()

    assert data2["running"] is False
    assert data2.get("restored") is True
    assert data2["file"] == data["file"]
    assert len(data2["rows"]) == 1


def test_download_returns_one_line_per_simulation(monkeypatch):
    client = _client(monkeypatch)
    client.post("/api/sim/run", json={"simulations": 2, "matches": 1})
    _wait_done(client)

    res = client.get("/api/sim/download")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("application/x-ndjson")
    rader = [json.loads(ln) for ln in res.text.splitlines() if ln.strip()]
    assert [r["simulering"] for r in rader] == [1, 2]


def test_download_without_simulations_is_404(monkeypatch):
    client = _client(monkeypatch)
    assert client.get("/api/sim/download").status_code == 404



def test_the_run_is_checked_in_to_the_log_repo(monkeypatch, log_repo):
    """Hela körningen checkas in samlad, under simuleringar/ i loggrepet."""
    client = _client(monkeypatch, push=True)
    client.post("/api/sim/run", json={"simulations": 2, "matches": 1})
    data = _wait_done(client)

    assert data["push_status"] == "Incheckat och pushat."
    assert data["sim_folder"] == "simuleringar"

    # Filen ligger i klonen, i sin egen katalog, med en rad per simulering.
    kopia = Path(os.environ["MEIER_LOGS_DIR"]) / "simuleringar" / data["file"]
    assert kopia.is_file()
    rader = [
        json.loads(ln) for ln in kopia.read_text(encoding="utf-8").splitlines() if ln
    ]
    assert [r["simulering"] for r in rader] == [1, 2]

    # Och den nådde fjärren, utan att röra serieloggarna i roten.
    namn = _git("ls-tree", "-r", "--name-only", "HEAD", cwd=log_repo).stdout.split()
    assert f"simuleringar/{data['file']}" in namn
    assert "README.md" in namn

    # Den lokala kopian ligger kvar, så nedladdningen fungerar efteråt.
    assert _fil(data).is_file()


def test_push_status_is_remembered_after_a_restart(monkeypatch, log_repo):
    client = _client(monkeypatch, push=True)
    client.post("/api/sim/run", json={"simulations": 1, "matches": 1})
    _wait_done(client)

    monkeypatch.setattr(web_app, "_sim_job", None)
    data = client.get("/api/sim/status").json()

    assert data["restored"] is True
    assert data["push_status"] == "Incheckat och pushat."


def test_the_analysis_skips_simulation_files(monkeypatch, tmp_path):
    """Simuleringsfilerna ligger i samma katalog men hör inte i analyslistan."""
    client = _client(monkeypatch)
    katalog = Path(os.environ["MEIER_LOCAL_LOG_DIR"])
    (katalog / "simuleringar-2026-12-11-095713.jsonl").write_text(
        '{"typ": "simulering"}\n', encoding="utf-8"
    )
    (katalog / "2026-12-11-070000.jsonl").write_text('{"game": 1}\n', encoding="utf-8")

    namn = [e["name"] for e in client.get("/api/analysis/logs").json()["logs"]]

    assert namn == ["2026-12-11-070000.jsonl"]
