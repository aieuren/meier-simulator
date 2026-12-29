"""Slumpspelarna: att profilen dras, när den dras, och att den går att läsa efteråt.

Proven spelar matcher utan LLM, så de går på millisekunder. Det som prövas är
inte vem som vinner utan **vilka värden som gällde**: att en match drar nytt, att
en serie behåller sitt drag, och att kvittot skriver ut det som gällde.
"""

from meier import match
from meier.agents.roster import ROSTER
from meier.kvitto import av_protokoll, av_serie
from meier.slump import (
    DRAGEN,
    RIMLIGT,
    TAL,
    drag_profil,
    drag_profiler,
    drag_taktik,
    gemensamma_regler,
    taktikerna,
)
from meier.taktik import BLUFFKLIV

SLUMPAR = ("slump1", "slump2", "slump3", "slump4")
UTAN_LLM = {"decide_with_llm": False, "read_with_llm": False}


def _params(rec: dict, namn: str) -> dict:
    return next(p for p in rec["players"] if p["name"] == namn)["params"]


def _taktik(rec: dict, namn: str) -> str:
    return next(p for p in rec["players"] if p["name"] == namn)["taktik"]


def test_de_fyra_slumpspelarna_finns_och_ar_markerade():
    for i, nyckel in enumerate(SLUMPAR, start=1):
        profil = ROSTER[nyckel]
        assert profil.slump is True
        assert profil.name == f"Slumpen {i}"
        assert profil.role.slump is True
    # De vanliga spelarna är inte slumpspelare.
    for nyckel in ("axel", "berit", "cecilia", "david", "elsa", "helge", "inga"):
        assert ROSTER[nyckel].slump is False


def test_dragningen_ger_tal_i_spannet_och_en_dragen_taktik():
    namnen = {t.namn for t in taktikerna()}
    assert namnen == {
        "beräknande",
        "default",
        "kallhamrad",
        "listig",
        "misstänksam",
        "oberäknelig",
        "tålmodig",
    }
    for _ in range(20):
        profil = drag_profil(ROSTER["slump1"])
        assert profil.slump is True
        for namn in TAL:
            varde = getattr(profil.params, namn)
            assert 0.0 <= varde <= 1.0
            # Två decimaler: ett drag som går att skriva av utan att tappa något.
            assert round(varde, 2) == varde
        assert profil.taktik.namn == DRAGEN


def test_taktikens_tal_dras_inom_rimliga_intervall():
    """Intervallen är dokumentets, inte kodens: se styrfiler.md avsnitt 4."""
    for _ in range(50):
        taktik = drag_taktik()
        for namn, (låg, hög) in RIMLIGT.items():
            varde = getattr(taktik.tal, namn)
            assert låg <= varde <= hög, (namn, varde, låg, hög)
            assert round(varde, 2) == varde
        assert taktik.tal.synrisk_lägst <= taktik.tal.synrisk_högst


def test_reglerna_ar_filernas_och_bluffklivet_lottas():
    regler = gemensamma_regler()
    assert set(regler) == {
        regel for taktik in taktikerna() for regel in taktik.taktikregler
    }
    # Fyra unika regler i dag: bägaren tillbaka, 21 skickas, och misstänksams
    # syn på svag styrka. En ny regel i en fil ska slå igenom här.
    assert len(regler) == 4
    for taktik in (drag_taktik() for _ in range(5)):
        assert taktik.taktikregler == regler
    assert {drag_taktik().bluffkliv for _ in range(40)} == set(BLUFFKLIV)


def test_klivvikt_dras_over_noll_och_kurvan_foljer_med():
    """Klivkurvan är vilande i alla filer; draget kan sätta den i spel."""
    taktiker = [drag_taktik() for _ in range(50)]
    assert any(t.tal.klivvikt > 0 for t in taktiker)
    for taktik in taktiker:
        if taktik.tal.klivvikt > 0:
            assert taktik.tal.kliv_ett or taktik.tal.kliv_mellan or taktik.tal.kliv_stort


def test_en_dragen_taktik_med_klivvikt_spelar_klart():
    import random

    rng = random.Random(11)
    for _ in range(500):
        profil = drag_profil(ROSTER["slump1"], rng=rng)
        if profil.taktik.tal.klivvikt > 0:
            break
    else:
        raise AssertionError("500 dragningar gav ingen klivvikt")
    rec = match.play_match(
        ["axel", "slump1"], profiles={"slump1": profil}, **UTAN_LLM
    ).to_dict()
    assert rec["winner"]


def test_dragningen_ger_olika_profiler():
    dragna = {
        tuple(getattr(drag_profil(ROSTER["slump1"]).params, n) for n in TAL)
        for _ in range(10)
    }
    assert len(dragna) > 1, "tio dragningar gav samma profil"


def test_bara_slumpspelarna_dras():
    dragna = drag_profiler(["axel", "slump2", "cecilia"])
    assert set(dragna) == {"slump2"}


def test_en_match_drar_nytt_och_en_serie_behaller_sitt_drag():
    """Kärnan i uppförandet: per match i En match, en gång per serie."""
    en = match.play_match(["axel", "slump1"], **UTAN_LLM).to_dict()
    tva = match.play_match(["axel", "slump1"], **UTAN_LLM).to_dict()
    assert _params(en, "Slumpen 1") != _params(tva, "Slumpen 1"), (
        "två enskilda matcher ska dra olika profiler"
    )

    serie = [
        rec.to_dict()
        for rec in match.run_matches(["axel", "slump1", "slump2"], 3, **UTAN_LLM)
    ]
    for rec in serie[1:]:
        assert _params(rec, "Slumpen 1") == _params(serie[0], "Slumpen 1")
        assert _taktik(rec, "Slumpen 1") == _taktik(serie[0], "Slumpen 1")
        assert _params(rec, "Slumpen 2") == _params(serie[0], "Slumpen 2")


def test_den_dragna_profilen_ar_den_som_spelar():
    dragna = drag_profiler(["axel", "slump1"])
    rec = match.play_match(["axel", "slump1"], profiles=dragna, **UTAN_LLM).to_dict()
    # Förmågorna följer med i posten också: de hör till profilen.
    assert _params(rec, "Slumpen 1") == {
        **{namn: getattr(dragna["slump1"].params, namn) for namn in TAL},
        "förutseende": dragna["slump1"].params.förutseende,
    }
    assert _taktik(rec, "Slumpen 1") == dragna["slump1"].taktik.namn


def test_protokollet_bar_taktikens_namn_och_slumpspar():
    rec = match.play_match(["axel", "slump1", "berit"], **UTAN_LLM).to_dict()
    spelare = {p["name"]: p for p in rec["players"]}
    assert spelare["Slumpen 1"]["slump"] is True
    assert spelare["Axel"]["slump"] is False
    assert spelare["Slumpen 1"]["taktik"] == DRAGEN
    assert spelare["Berit"]["taktik"] == "tålmodig"
    assert spelare["Axel"]["taktik"] == "default"


def test_uppsattningen_ar_stabil_i_en_serie_och_ostabil_nar_profilen_byts():
    serie = [
        rec.to_dict()
        for rec in match.run_matches(["axel", "slump1"], 2, **UTAN_LLM)
    ]
    assert match.summarize(serie)["setup"]["stable"] is True
    assert match.summarize(serie)["setup"]["role_detail"]["slump1"]["taktik"]

    # Samma roll med två olika drag: siffrorna gäller då blandade profiler.
    olika = [
        match.play_match(["axel", "slump1"], profiles=drag_profiler(["axel", "slump1"]), **UTAN_LLM).to_dict()
        for _ in range(2)
    ]
    assert match.summarize(olika)["setup"]["stable"] is False


def test_kvittot_for_en_match_visar_profil_taktik_och_utfall():
    rec = match.play_match(["axel", "slump1"], **UTAN_LLM).to_dict()
    text = av_protokoll(rec)
    assert text.startswith("MEIER – EN MATCH")
    assert "Taktik" in text and "Vinster" not in text
    assert "Slumpen 1" in text and "Axel" in text
    # Talen skrivs med komma, som resten av simulatorn.
    assert "," in text
    assert "default" in text
    assert "Profilerna drogs för den här matchen: Slumpen 1." in text
    assert rec["winner"] in text


def test_kvittot_for_en_serie_visar_profilen_som_gällde():
    serie = [
        rec.to_dict()
        for rec in match.run_matches(["axel", "slump1", "berit"], 2, **UTAN_LLM)
    ]
    text = av_serie(serie)
    assert text.startswith("MEIER – MATCHSERIE")
    assert "2 matcher" in text
    assert "Taktik" in text and "Vinst%" in text
    assert "Slumpen 1" in text and "tålmodig" in text
    assert "Profilerna drogs vid seriens början och gällde hela serien: Slumpen 1." in text


def test_kvittot_sager_till_nar_profilen_byttes_under_serien():
    olika = [
        match.play_match(["axel", "slump1"], profiles=drag_profiler(["axel", "slump1"]), **UTAN_LLM).to_dict()
        for _ in range(2)
    ]
    text = av_serie(olika)
    assert "profilen ändrades under serien" in text


def test_kvittot_for_en_match_som_foll_bort_sager_det():
    text = av_protokoll(
        {"failed": True, "game": 1, "error": "LLMError: 503", "finished_at": None}
    )
    assert "föll bort" in text
    assert "LLMError: 503" in text
