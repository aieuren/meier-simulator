"""Taktikfilerna är källan för talen, och formeln bor i koden.

Testerna vaktar tre saker: att de medföljande filerna ger exakt dagens spel, att
ett ändrat tal verkligen ändrar spelet, och att en fil med fel i inte laddar
tyst.
"""

from __future__ import annotations

import random
import re
from dataclasses import replace

import pytest

from meier import policy, rules
from meier.agents.roster import ROSTER
from meier.taktik import (
    PROFILER,
    SPELARE,
    SPELREGLER,
    TAKTIKER,
    Tal,
    TaktikFel,
    ladda_profilfil,
    ladda_spelarfil,
    ladda_taktik,
)

AXELS_PARAMS = ROSTER["axel"].params


def _fil(tmp_path, text: str):
    path = tmp_path / "taktik.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def _taktik(tmp_path, text: str):
    return ladda_taktik(_fil(tmp_path, text))


def test_den_medfoljande_taktiken_ger_dagens_tal():
    """default.yaml ska vara dagens spel, inte ett ungefär."""
    taktik = ladda_taktik(TAKTIKER / "default.yaml")
    # default.yaml bär bordets egna tal; ``Tal()`` är formelns nolläge.
    assert taktik.tal == replace(Tal(), synrisk_justering=-0.54)
    assert taktik.spelregler == SPELREGLER
    # Bastaktiken äger varvslutet: syna sitt eget falska påstående, slå det sanna.
    assert [(r.text, r.gör) for r in taktik.taktikregler] == [
        ("jag sade påståendet och påståendet är falskt", "syna"),
        ("jag sade påståendet och påståendet är sant", "slå"),
    ]


def test_profilerna_kommer_ur_filerna():
    """Registret ska läsa namn och pekare ur spelarfilen, talen ur profilen."""
    for nyckel, profil in ROSTER.items():
        spelare = ladda_spelarfil(SPELARE / f"{nyckel}.yaml")
        tal = ladda_profilfil(PROFILER / f"{spelare['profil']}.yaml")
        assert profil.key == nyckel
        assert profil.name == spelare["namn"]
        assert profil.description == spelare["beskrivning"]
        assert profil.profile_key == spelare["profil"]
        assert profil.params.caution == tal["params"]["caution"]
        assert profil.params.statistics_trust == tal["params"]["statistics_trust"]
        assert profil.params.unpredictability == tal["params"]["unpredictability"]
        assert profil.params.opponent_profiling == tal["params"]["opponent_profiling"]
        # Förmågorna hör också till profilen, och standard är "inget" och "allt".
        assert profil.params.förutseende == tal["params"].get("förutseende", 0.0)
        assert profil.params.minne == tal["params"].get("minne")
        assert profil.taktik.namn == spelare["taktik"]
        assert profil.slump == spelare["slump"]
    assert ROSTER["axel"].uses_llm is False
    assert ROSTER["berit"].uses_llm is True


def test_filen_ger_samma_beslut_som_samma_tal_i_koden():
    """En fil som skriver samma tal som koden ska ge exakt samma beslut."""
    taktik = ladda_taktik(TAKTIKER / "default.yaml")
    for claim in rules.RANKING:
        gammal = policy.BasePolicy(AXELS_PARAMS, rng=random.Random(11), tal=taktik.tal)
        ny = policy.BasePolicy(AXELS_PARAMS, rng=random.Random(11), tal=taktik.tal)
        assert gammal.decide_response(claim).to_dict() == ny.decide_response(claim).to_dict()

        gammal = policy.BasePolicy(AXELS_PARAMS, rng=random.Random(12))
        ny = policy.BasePolicy(AXELS_PARAMS, rng=random.Random(12), tal=taktik.tal)
        assert gammal.decide_full_lap(claim).to_dict() == ny.decide_full_lap(claim).to_dict()

        gammal = policy.BasePolicy(AXELS_PARAMS, rng=random.Random(13))
        ny = policy.BasePolicy(AXELS_PARAMS, rng=random.Random(13), tal=taktik.tal)
        assert gammal.decide_raise(claim).to_dict() == ny.decide_raise(claim).to_dict()

        for föregående in (None, rules.RANKING[1]):
            assert gammal.decide_claim(
                claim, previous_claim=föregående
            ).to_dict() == ny.decide_claim(
                claim, previous_claim=föregående
            ).to_dict()


def test_ett_annat_tal_ger_ett_annat_spel(tmp_path):
    """Högre synförsprång ska syna oftare. Det är hela poängen med att talen bor i filen."""
    dagens = Tal().synförsprång
    text = re.sub(
        rf"(synförsprång: +){dagens:.2f}".replace(".", r"\."),
        r"\g<1>0.60",
        (TAKTIKER / "default.yaml").read_text(encoding="utf-8"),
    )
    generös = _taktik(tmp_path, text)

    def antal_syner(tal):
        pol = policy.BasePolicy(AXELS_PARAMS, rng=random.Random(3), tal=tal)
        return sum(
            1
            for _ in range(40)
            for claim in rules.RANKING
            if pol.decide_response(claim).action == "syna"
        )

    assert antal_syner(generös.tal) > antal_syner(Tal())


def test_okand_nyckel_faller(tmp_path):
    text = "namn: default\ntall:\n  blufftro_utan_bedömning: 0.4\n"
    with pytest.raises(TaktikFel, match="okända nycklar"):
        _taktik(tmp_path, text)


def test_okant_tal_faller(tmp_path):
    text = "namn: default\nantaganden:\n  blufftro_utan_bedömning: 0.4\n  piff: 1\n"
    with pytest.raises(TaktikFel, match="okända nycklar i antaganden"):
        _taktik(tmp_path, text)


def test_talet_maste_vara_ett_tal(tmp_path):
    text = "namn: default\nantaganden:\n  synrisk_justering: mycket\n"
    with pytest.raises(TaktikFel, match="ska vara ett tal"):
        _taktik(tmp_path, text)


def test_borttagen_nyckel_namnges_i_felet(tmp_path):
    """En fil som skriver in det borttagna talet ska säga vilket tal det gäller.

    Filen ska inte tyst räknas som om raden inte fanns: den som skrivit in
    försiktighetsberoendet vill veta att det ligger i försiktigheten nu.
    """
    text = (
        "namn: gammal\nbeteende:\n"
        "  synförsprång: 0.26\n"
        "  synförsprång_per_försiktighet: 0.10\n"
    )
    with pytest.raises(TaktikFel, match="synförsprång_per_försiktighet"):
        _taktik(tmp_path, text)


def test_dubblettnyckel_faller(tmp_path):
    """PyYAML tar annars tyst den sista, och en rad försvinner."""
    text = "namn: default\nbeteende:\n  synförsprång: 0.13\n  synförsprång: 0.20\n"
    with pytest.raises(TaktikFel, match="dubblettnyckel"):
        _taktik(tmp_path, text)


def test_bluffkliv_lases_ur_filen(tmp_path):
    """Flaggan väljer väg för en tvingad bluff, och standarden är minsta klivet."""
    assert _taktik(tmp_path, "namn: default\n").bluffkliv == "minsta"
    text = "namn: default\nbeteende:\n  bluffkliv: tärning\n"
    assert _taktik(tmp_path, text).bluffkliv == "tärning"


def test_okant_bluffkliv_faller(tmp_path):
    text = "namn: default\nbeteende:\n  bluffkliv: slump\n"
    with pytest.raises(TaktikFel, match="bluffkliv"):
        _taktik(tmp_path, text)


def test_flaggan_ger_samma_spel_som_talet_gav(tmp_path):
    """En fil med flaggan ger exakt de beslut koden ger med samma flagga."""
    taktik = _taktik(tmp_path, "namn: default\nbeteende:\n  bluffkliv: tärning\n")
    ur_filen = policy.BasePolicy(
        AXELS_PARAMS, tal=taktik.tal, bluffkliv=taktik.bluffkliv, rng=random.Random(4)
    )
    direkt = policy.BasePolicy(
        AXELS_PARAMS, tal=taktik.tal, bluffkliv="tärning", rng=random.Random(4)
    )
    for previous in (None, *rules.RANKING):
        for shown in rules.RANKING:
            if previous is not None and not rules.higher_options(previous):
                continue
            a = ur_filen.decide_claim(shown, previous_claim=previous)
            b = direkt.decide_claim(shown, previous_claim=previous)
            assert (a.action, a.claim) == (b.action, b.claim)


def test_fel_regelversion_faller(tmp_path):
    text = "namn: default\nspelregler: meier-1999-01\n"
    with pytest.raises(TaktikFel, match="meier-1999-01"):
        _taktik(tmp_path, text)


def test_taktikregelet_slar_igenom(tmp_path):
    text = (
        "namn: default\n"
        "taktikregler:\n"
        "  - om: liv är 1 och påståendet är 41\n"
        "    gör: syna\n"
    )
    taktik = _taktik(tmp_path, text)
    assert len(taktik.taktikregler) == 1

    for frö in range(30):
        modig = policy.BasePolicy(
            AXELS_PARAMS, rng=random.Random(frö), tal=taktik.tal, taktikregler=taktik.taktikregler
        )
        beslut = modig.decide_response(41, lives=1)
        assert beslut.action == "syna"
        assert "liv är 1" in beslut.reason

    # Med tre liv kvar gäller formeln, och då synar han inte.
    for frö in range(30):
        vanlig = policy.BasePolicy(
            AXELS_PARAMS, rng=random.Random(frö), tal=taktik.tal, taktikregler=taktik.taktikregler
        )
        assert vanlig.decide_response(41, lives=3).action != "syna"


def test_taktikregel_ordningen_spelar_roll(tmp_path):
    text = (
        "namn: default\n"
        "taktikregler:\n"
        "  - om: påståendet är 31\n"
        "    gör: syna\n"
        "  - om: påståendet är 31\n"
        "    gör: skicka\n"
    )
    taktik = _taktik(tmp_path, text)
    pol = policy.BasePolicy(AXELS_PARAMS, tal=taktik.tal, taktikregler=taktik.taktikregler)
    assert pol.decide_response(31).action == "syna"


def test_taktikregel_med_okant_namn_faller(tmp_path):
    text = (
        "namn: default\n"
        "taktikregler:\n"
        "  - om: tärningarna är 11\n"
        "    gör: syna\n"
    )
    with pytest.raises(TaktikFel, match="underlaget"):
        _taktik(tmp_path, text)


def test_taktikregel_med_okand_handling_faller(tmp_path):
    text = (
        "namn: default\n"
        "taktikregler:\n"
        "  - om: liv är 1\n"
        "    gör: satsa\n"
    )
    with pytest.raises(TaktikFel, match="handling"):
        _taktik(tmp_path, text)


def test_taktikregel_som_slar_mot_meier_faller(tmp_path):
    text = (
        "namn: default\n"
        "taktikregler:\n"
        "  - om: påståendet är Meier\n"
        "    gör: slå\n"
    )
    with pytest.raises(TaktikFel, match="högst"):
        _taktik(tmp_path, text)


def test_taktikregel_som_slar_utan_att_binda_pastaendet_faller(tmp_path):
    text = (
        "namn: default\n"
        "taktikregler:\n"
        "  - om: liv är 1\n"
        "    gör: slå\n"
    )
    with pytest.raises(TaktikFel, match="binda påståendet"):
        _taktik(tmp_path, text)


def test_taktikregel_som_slar_ar_lagligt(tmp_path):
    text = (
        "namn: default\n"
        "taktikregler:\n"
        "  - om: påståendet är 31\n"
        "    gör: slå\n"
    )
    taktik = _taktik(tmp_path, text)
    pol = policy.BasePolicy(AXELS_PARAMS, tal=taktik.tal, taktikregler=taktik.taktikregler)
    assert pol.decide_response(31).action == "slå"


PROFILTAL = (
    "  försiktighet: 0.5\n"
    "  statistiktilltro: 0.5\n"
    "  oförutsägbarhet: 0.2\n"
    "  motståndarprofilering: 0.0\n"
)


def _profil(tmp_path, text: str):
    path = tmp_path / "profil.yaml"
    path.write_text(text, encoding="utf-8")
    return ladda_profilfil(path)


def _spelare(tmp_path, text: str):
    path = tmp_path / "spelare.yaml"
    path.write_text(text, encoding="utf-8")
    return ladda_spelarfil(path)


def test_profilfilen_lases_som_namn_och_fyra_tal(tmp_path):
    data = _profil(tmp_path, f"namn: X\ntalen:\n{PROFILTAL}")
    assert data["namn"] == "X"
    assert data["params"] == {
        "caution": 0.5,
        "statistics_trust": 0.5,
        "unpredictability": 0.2,
        "opponent_profiling": 0.0,
    }
    # Profilen är bara tal. Speltaktiken hör till spelaren.
    assert "taktik" not in data


def test_profilen_ager_ingen_speltaktik(tmp_path):
    """Taktiken står i spelarfilen, så en taktik i profilfilen ska fällas."""
    text = f"namn: X\nspeltaktik: default\ntalen:\n{PROFILTAL}"
    with pytest.raises(TaktikFel, match="okända nycklar"):
        _profil(tmp_path, text)


def test_profil_med_okand_parameter_faller(tmp_path):
    text = f"namn: X\ntalen:\n{PROFILTAL}  modighet: 0.5\n"
    with pytest.raises(TaktikFel, match="okända nycklar"):
        _profil(tmp_path, text)


def test_profil_utan_namn_faller(tmp_path):
    with pytest.raises(TaktikFel, match="namn"):
        _profil(tmp_path, f"talen:\n{PROFILTAL}")


def test_profil_utan_talen_faller(tmp_path):
    """De fyra talen ska ligga under talen:, inte bredvid."""
    text = "namn: X\nförsiktighet: 0.5\n"
    with pytest.raises(TaktikFel, match="talen"):
        _profil(tmp_path, text)


def test_profil_som_saknar_ett_tal_faller(tmp_path):
    text = (
        "namn: X\ntalen:\n"
        "  försiktighet: 0.5\n"
        "  statistiktilltro: 0.5\n"
        "  oförutsägbarhet: 0.2\n"
    )
    with pytest.raises(TaktikFel, match="motståndarprofilering"):
        _profil(tmp_path, text)


def test_profil_med_parameter_utanfor_skalan_faller(tmp_path):
    text = (
        "namn: X\ntalen:\n"
        "  försiktighet: 1.5\n"
        "  statistiktilltro: 0.5\n"
        "  oförutsägbarhet: 0.2\n"
        "  motståndarprofilering: 0.0\n"
    )
    with pytest.raises(TaktikFel, match="mellan 0 och 1"):
        _profil(tmp_path, text)


def test_profil_med_sant_som_tal_faller(tmp_path):
    text = (
        "namn: X\ntalen:\n"
        "  försiktighet: true\n"
        "  statistiktilltro: 0.5\n"
        "  oförutsägbarhet: 0.2\n"
        "  motståndarprofilering: 0.0\n"
    )
    with pytest.raises(TaktikFel, match="ska vara ett tal"):
        _profil(tmp_path, text)


def test_spelarfilen_pekar_pa_profil_och_speltaktik(tmp_path):
    data = _spelare(
        tmp_path,
        "spelarnamn: X\nbeskrivning: >\n  En spelare.\n"
        "profil: grund\nspeltaktik: listig\n",
    )
    assert data["namn"] == "X"
    assert data["beskrivning"] == "En spelare."
    assert data["profil"] == "grund"
    assert data["taktik"] == "listig"
    assert data["slump"] is False


def test_spelarfilen_har_default_taktik(tmp_path):
    data = _spelare(tmp_path, "spelarnamn: X\nprofil: grund\n")
    assert data["taktik"] == "default"


def test_spelarfil_utan_profil_faller(tmp_path):
    with pytest.raises(TaktikFel, match="profil"):
        _spelare(tmp_path, "spelarnamn: X\nspeltaktik: default\n")


def test_spelarfil_med_tal_i_stallet_for_pekare_faller(tmp_path):
    """Talen hör till profilen, så en andel i spelarfilen ska fällas."""
    text = f"spelarnamn: X\nprofil:\n{PROFILTAL}"
    with pytest.raises(TaktikFel, match="nyckeln till en fil"):
        _spelare(tmp_path, text)


def test_pekare_till_saknad_profil_namnger_spelarfilen(tmp_path, monkeypatch):
    from meier.agents import roster

    (tmp_path / "axel.yaml").write_text(
        "spelarnamn: Axel\nprofil: finnsinte\n", encoding="utf-8"
    )
    monkeypatch.setattr(roster, "SPELARE", tmp_path)
    monkeypatch.setattr(roster, "_ORDNING", ("axel",))
    with pytest.raises(TaktikFel, match="spelare/axel.yaml pekar på profilen"):
        roster._bygg_roster()


def test_tva_spelare_med_samma_spelarnamn_faller(tmp_path, monkeypatch):
    """Namnet är spelarens identitet, så en kopia av en fil avslöjas av namnet."""
    from meier.agents import roster

    for nyckel in ("axel", "berit"):
        (tmp_path / f"{nyckel}.yaml").write_text(
            "spelarnamn: Axel\nprofil: grund\n", encoding="utf-8"
        )
    monkeypatch.setattr(roster, "SPELARE", tmp_path)
    monkeypatch.setattr(roster, "_ORDNING", ("axel", "berit"))
    with pytest.raises(ValueError, match="unika"):
        roster._bygg_roster()


def test_tva_spelare_kan_dela_profil(tmp_path, monkeypatch):
    """En delad profil är ett giltigt val: samma tal, olika speltaktik."""
    from meier.agents import roster

    (tmp_path / "ena.yaml").write_text(
        "spelarnamn: Ena\nprofil: grund\nspeltaktik: default\n", encoding="utf-8"
    )
    (tmp_path / "andra.yaml").write_text(
        "spelarnamn: Andra\nprofil: grund\nspeltaktik: listig\n", encoding="utf-8"
    )
    monkeypatch.setattr(roster, "SPELARE", tmp_path)
    monkeypatch.setattr(roster, "_ORDNING", ("ena", "andra"))
    byggd = roster._bygg_roster()
    assert byggd["ena"].profile_key == byggd["andra"].profile_key == "grund"
    assert byggd["ena"].params == byggd["andra"].params
    assert byggd["ena"].taktik.namn != byggd["andra"].taktik.namn


def test_synrisken_foljer_tarningarna():
    """Risken är hur ofta påståendet är falskt, gånger spelarens justering."""
    pol = policy.BasePolicy(AXELS_PARAMS, tal=replace(Tal(), synrisk_justering=-0.5))
    for claim in rules.RANKING:
        förväntat = policy.CALL_ODDS[claim].p_win * 0.5
        assert pol._p_called(claim) == pytest.approx(förväntat)
    assert pol._p_called(rules.RANKING[-1]) == 0.0, "31 kan aldrig vara falskt"
    assert pol._p_called(rules.MEIER) > pol._p_called(rules.RANKING[-2]), (
        "Meier är nästan alltid falskt, alltså synas det oftast"
    )


@pytest.mark.parametrize("varde", ["-1.5", "1.2", "-3"])
def test_justeringen_har_en_egen_grans(tmp_path, varde):
    """Justeringen får vara negativ, men bara ner till −1."""
    text = f"namn: default\nantaganden:\n  synrisk_justering: {varde}\n"
    with pytest.raises(TaktikFel, match="mellan -1 och 1"):
        _taktik(tmp_path, text)


def test_varje_tal_har_en_mening():
    """Ett nytt tal får inte smyga in utan en mening i gränssnittet."""
    from dataclasses import fields

    from meier.taktik import MENINGAR, ORDNING, tal_rader

    namn = {f.name for f in fields(Tal)}
    assert set(MENINGAR) == namn
    assert set(ORDNING) == namn
    rader = tal_rader(Tal())
    assert [r["nyckel"] for r in rader] == list(ORDNING)
    rad = {r["nyckel"]: r for r in rader}
    försprång = f"{Tal().synförsprång:.2f}".replace(".", ",")
    assert rad["synförsprång"]["visas"] == f"{försprång} liv"
    assert f"{försprång} liv" in rad["synförsprång"]["mening"]
    assert rad["synrisk_justering"]["namn"] == "Justering av risken att bli synad"
    assert rad["synrisk_justering"]["visas"] == "0 %"
    assert rad["annans_liv_vikt"]["visas"] == "50 %"


def test_minne_lases_ur_profilen(tmp_path):
    """``minne`` är ett antal avslöjade påståenden, inte en andel."""
    data = _profil(tmp_path, f"namn: X\ntalen:\n{PROFILTAL}  minne: 12\n")
    assert data["params"]["minne"] == 12


def test_utan_minne_minns_hela_serien(tmp_path):
    data = _profil(tmp_path, f"namn: X\ntalen:\n{PROFILTAL}")
    assert "minne" not in data["params"]


@pytest.mark.parametrize("varde", ["0", "-3", "2.5", "tolv", "true"])
def test_minne_maste_vara_ett_heltal_over_noll(tmp_path, varde):
    with pytest.raises(TaktikFel, match="minne"):
        _profil(tmp_path, f"namn: X\ntalen:\n{PROFILTAL}  minne: {varde}\n")


def test_taktikregeln_kan_lasa_om_paståendet_var_spelarens_eget(tmp_path):
    """Fakta om det egna påståendet finns bara när bägaren kommit tillbaka.

    Den som vet att den bluffade får syna, och taktiken säger att den ska göra
    det. Formeln räknar med tärningarna och skulle låta bli. Det är en karaktär,
    inte ett tal.
    """
    text = (
        "namn: default\n"
        "taktikregler:\n"
        "  - om: jag sade påståendet och påståendet är falskt\n"
        "    gör: syna\n"
    )
    taktik = _taktik(tmp_path, text)
    pol = policy.BasePolicy(AXELS_PARAMS, tal=taktik.tal, taktikregler=taktik.taktikregler)

    # Utan kunskap (None) gäller formeln, och då synar han inte ett lågt påstående.
    assert pol.decide_lap_end(31, lives=3, knows_false=None).action == "slå"
    # Med kunskapen slår regeln igenom.
    beslut = pol.decide_lap_end(31, lives=3, knows_false=True)
    assert beslut.action == "syna"
    assert "påståendet är falskt" in beslut.reason


def test_en_spelare_kan_hoja_fast_synen_ar_gratis(tmp_path):
    """Regeln får gå andra vägen också: höja fast synen är gratis."""
    text = (
        "namn: default\n"
        "taktikregler:\n"
        "  - om: jag sade påståendet och påståendet är falskt\n"
        "    gör: slå\n"
    )
    taktik = _taktik(tmp_path, text)
    pol = policy.BasePolicy(AXELS_PARAMS, tal=taktik.tal, taktikregler=taktik.taktikregler)
    assert pol.decide_lap_end(52, lives=3, knows_false=True).action == "slå"


# -- Underlaget: platsen ---------------------------------------------------
def test_platsen_gar_att_skriva_som_en_regel(tmp_path):
    """Namnet har mellanslag, och det ska gå att läsa som svenska."""
    text = (
        "namn: prov\n"
        "taktikregler:\n"
        "  - om: svar kvar i varvet är 1 och den som satte påståendet tittade\n"
        "    gör: syna\n"
    )
    taktik = _taktik(tmp_path, text)
    pol = policy.BasePolicy(
        policy.AgentParams(), tal=taktik.tal, taktikregler=taktik.taktikregler
    )
    assert pol.decide_response(52, svar_kvar=1, tittade=True).action == "syna"
    # Regeln gäller bara platsen: utan den faller beslutet på formeln.
    assert pol.decide_response(52, svar_kvar=2, tittade=True).action != "syna"


def test_faktumet_gar_att_skriva_utan_operator(tmp_path):
    text = (
        "namn: prov\n"
        "taktikregler:\n"
        "  - om: den som satte påståendet tittade\n"
        "    gör: syna\n"
    )
    taktik = _taktik(tmp_path, text)
    pol = policy.BasePolicy(
        policy.AgentParams(), tal=taktik.tal, taktikregler=taktik.taktikregler
    )
    assert pol.decide_response(31, tittade=True).action == "syna"
    assert pol.decide_response(31, tittade=False).action != "syna"


def test_faktum_med_operator_avvisas(tmp_path):
    """Ett faktum skrivs som en mening, inte som ``är 1``."""
    text = (
        "namn: prov\n"
        "taktikregler:\n"
        "  - om: den som satte påståendet tittade är 1\n"
        "    gör: syna\n"
    )
    with pytest.raises(TaktikFel, match="blandar ett faktum med ett tal"):
        _taktik(tmp_path, text)


def test_slag_pa_platsen_kraver_ett_bundet_pastende(tmp_path):
    """Platsen ger ingen frihet att slå: över Meier finns inget att höja.

    Bara fakta om det egna påståendet (varvslutet) får slå fritt, för där är
    slaget ett omslag.
    """
    text = (
        "namn: prov\n"
        "taktikregler:\n"
        "  - om: svar kvar i varvet är 1\n"
        "    gör: slå\n"
    )
    with pytest.raises(TaktikFel, match="binda påståendet"):
        _taktik(tmp_path, text)


def test_dokumentets_namn_ar_kodens_underlag():
    """Namntabellen i dokumentationen får inte glida ifrån koden.

    Två håll: varje namn i `UNDERLAG` ska nämnas i tabellerna, och raden för
    "Svara på påstående" får inte lova ett namn som koden inte har. Glider de
    isär beskriver dokumentet ett språk som inte finns — det var så `min_bluff`
    och `min_sanning` blev kvar i en punktlista efter att de bytts mot tre
    meningar. Den listan fångar testet inte; tabellen gör det.
    """
    from meier.taktik import UNDERLAG

    text = (TAKTIKER.parent / "docs" / "styrfiler.md").read_text()
    rader = [rad for rad in text.splitlines() if rad.startswith("|")]
    dokumenterade = {namn for rad in rader for namn in re.findall(r"`([^`]+)`", rad)}
    saknas = set(UNDERLAG) - dokumenterade
    assert not saknas, f"underlaget har namn dokumentet inte nämner: {sorted(saknas)}"

    svar = next(rad for rad in rader if rad.startswith("| Svara på påstående"))
    egna = set(re.findall(r"`([^`]+)`", svar.split("|")[2]))
    påhittade = egna - set(UNDERLAG)
    assert not påhittade, f"dokumentet lovar namn koden inte har: {sorted(påhittade)}"


@pytest.mark.parametrize("nyckel", ["minne", "förutseende"])
def test_taktikfilen_ager_inte_formedlorna(tmp_path, nyckel):
    """Minnet och förutseendet är förmågor: de står i profilen, inte i taktiken."""
    with pytest.raises(TaktikFel, match="okända nycklar"):
        _taktik(tmp_path, f"namn: prov\n{nyckel}: 1\n")


def test_forutseende_utanfor_skalan_faller(tmp_path):
    text = f"namn: X\ntalen:\n{PROFILTAL}  förutseende: 1.5\n"
    with pytest.raises(TaktikFel, match="förutseende"):
        _profil(tmp_path, text)
