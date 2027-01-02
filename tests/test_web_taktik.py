"""Test för taktikfliken: varje spelares speltaktik ska gå att se.

Fram till 2026-11-27 hämtade endpointen alltid registrets första spelare, alltså
Axel, oavsett vem som satt vid bordet. Filips taktik gick därför inte att se i
appen, och flikens text lovade mer än den höll.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from meier.web import app as web_app


@pytest.fixture(autouse=True)
def _reset_active():
    yield
    web_app._active.set(list(web_app.STANDARD_SPELARE))


def _client() -> TestClient:
    return TestClient(web_app.app)


def _tal(data: dict) -> dict[str, float]:
    return {rad["nyckel"]: rad["värde"] for rad in data["tal"]}


def test_utan_roll_visas_den_forsta_aktiva_spelaren():
    data = _client().get("/api/taktik").json()
    assert data["roll"] == "axel"
    assert data["spelare"] == "Axel"
    assert data["taktik"] == "default"


def test_varje_aktiv_spelare_gar_att_valja():
    data = _client().get("/api/taktik").json()
    assert [v["roll"] for v in data["val"]] == list(web_app.STANDARD_SPELARE)


def test_filips_taktik_gar_att_se():
    data = _client().get("/api/taktik", params={"roll": "filip"}).json()
    assert data["spelare"] == "Filip"
    assert data["taktik"] == "beräknande"
    assert data["fil"] == "taktiker/beräknande.yaml"
    assert "värdet_av_annans_liv" in _tal(data)
    assert any(u["gör"] == "skicka" for u in data["taktikregler"])


def test_flaggan_visas_med_sin_mening():
    """Flikens tabell visar talen; flaggan visas med en mening ur taktiken."""
    data = _client().get("/api/taktik", params={"roll": "axel"}).json()
    assert data["sätt_att_bluffa"] == "minsta"
    assert "minsta lagliga höjningen" in data["sätt_att_bluffa_text"]


def test_talen_kommer_fran_den_valda_taktiken():
    axel = _client().get("/api/taktik", params={"roll": "axel"}).json()
    cecilia = _client().get("/api/taktik", params={"roll": "cecilia"}).json()
    assert cecilia["taktik"] == "misstänksam"
    assert _tal(axel) != _tal(cecilia)


def test_valet_foljer_bordet():
    web_app._active.set(["berit", "cecilia"])
    data = _client().get("/api/taktik").json()
    assert [v["roll"] for v in data["val"]] == ["berit", "cecilia"]
    assert data["roll"] == "berit"
    assert data["taktik"] == "tålmodig"


def test_okand_roll_faller():
    svar = _client().get("/api/taktik", params={"roll": "hugo"})
    assert svar.status_code == 400


def test_slumpspelare_som_inte_ar_med_gar_inte_att_valja():
    """Slumpspelarna drar sin taktik per match; registrets kopia är ingen sanning."""
    svar = _client().get("/api/taktik", params={"roll": "slump1"})
    assert svar.status_code == 400
