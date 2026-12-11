"""Test för simulerings-API:t (utan LLM-anrop).

Jobbet går i en bakgrundstråd, så testet väntar tills det är klart och
kontrollerar sedan raderna, filen på disk och nedladdningen. Simuleringen
checkas inte in i loggrepet; filen ligger i den lokala katalogen. Bordet är
fast — spelarvalet i fliken Spelarna styr inte simuleringen.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

from meier import simulering
from meier.web import app as web_app


def _client(monkeypatch) -> TestClient:
    monkeypatch.setenv("MEIER_LOCAL_LOG_DIR", tempfile.mkdtemp(prefix="meier-sim-"))
    monkeypatch.setenv("MEIER_LOGS_PUSH", "0")
    # Varje test börjar utan jobb i minnet, så pekfilen och filen avgör.
    monkeypatch.setattr(web_app, "_sim_job", None)
    return TestClient(web_app.app)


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
    assert data["totals"]["simuleringar"] == 2
    assert data["totals"]["matcher"] == 4

    # En rad per simulering i filen, och inget mer.
    rader = [
        json.loads(ln)
        for ln in _fil(data).read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    assert [r["simulering"] for r in rader] == [1, 2]


def test_the_board_is_fixed_and_ignores_roles(monkeypatch):
    """Spelarvalet i fliken Spelarna ska inte styra simuleringen."""
    client = _client(monkeypatch)
    res = client.post(
        "/api/sim/run",
        json={"simulations": 1, "matches": 1, "roles": ["berit", "cecilia"]},
    )
    assert res.status_code == 200

    data = _wait_done(client)
    assert [s["roll"] for s in data["rows"][0]["spelare"]] == simulering.bordet()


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
    assert data2["totals"]["matcher"] == 2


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
