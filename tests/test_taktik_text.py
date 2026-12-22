"""Taktiken som underlag i systemprompten.

Tal som säger något om bordet får modellen läsa. Trösklarna i samma fil stannar
i mekaniken, för som text blir de regler modellen följer i stället för att spela.
"""

from dataclasses import fields

from meier.agents.roster import Role, get_profile, make_player, make_rule_player
from meier.policy import AgentParams
from meier.taktik import (
    BARA_MEKANIK,
    MENINGAR,
    ORDNING,
    TILL_PROMPTEN,
    Taktik,
    Tal,
    Taktikregel,
    Villkor,
    taktik_text,
)


def _default() -> Taktik:
    return get_profile("berit").taktik


def _mening(nyckel: str, tal: Tal) -> str:
    """Meningen med talet ifyllt, oavsett om den räknar i andel eller i liv."""
    mall = MENINGAR[nyckel][2]
    varde = getattr(tal, nyckel)
    if "{p}" in mall:
        return mall.format(p=round(varde * 100))
    return mall.format(v=f"{varde:.2f}".replace(".", ","))


def test_varje_tal_ar_antingen_med_i_prompten_eller_utelamnat_med_skal():
    # Ett nytt tal i Tal får inte kunna smyga in i prompten, eller ut ur den.
    alla = {f.name for f in fields(Tal)}
    assert alla == set(ORDNING)
    assert set(TILL_PROMPTEN) | set(BARA_MEKANIK) == alla
    assert not set(TILL_PROMPTEN) & set(BARA_MEKANIK)
    assert all(skal.strip() for skal in BARA_MEKANIK.values())


def test_prompten_sager_samma_sak_som_taktikfliken():
    # Samma meningar, alltså kan gränssnittet och prompten inte glida isär.
    text = taktik_text(_default())
    for nyckel in TILL_PROMPTEN:
        assert _mening(nyckel, _default().tal) in text


def test_trosklarna_ar_inte_med():
    text = taktik_text(_default())
    for nyckel in BARA_MEKANIK:
        assert _mening(nyckel, _default().tal) not in text


def test_beskrivningen_ar_med_ordagrant():
    taktik = _default()
    assert " ".join(taktik.beskrivning.split()) in taktik_text(taktik)


def test_taktikregler_lamnas_aldrig_till_modellen():
    # En taktikregel är ett färdigt beslut. Det får inte bli en rad i prompten.
    utan = Taktik(namn="prova", beskrivning="En taktik.", tal=Tal())
    med = Taktik(
        namn="prova",
        beskrivning="En taktik.",
        tal=Tal(),
        taktikregler=(
            Taktikregel(
                villkor=(Villkor("motståndarens_liv", "<=", 1.0, "motståndaren har ett liv"),),
                gör="syna",
                text="Syna alltid när motståndaren har ett liv kvar.",
            ),
        ),
    )
    assert taktik_text(med) == taktik_text(utan)
    assert "Syna alltid" not in taktik_text(med)


def test_en_annan_taktik_ger_en_annan_prompt():
    # Det här är frågan användaren ställde: slår taktiken igenom för en LLM-spelare?
    snål = Taktik(
        namn="snål",
        beskrivning="Spelar försiktigt.",
        tal=Tal(synchans_lägst=0.02, synchans_högst=0.20, bluff_oppning=0.25),
    )
    spelare = make_rule_player("berit")
    fore = spelare.system_prompt()
    spelare.taktik = snål
    efter = spelare.system_prompt()
    assert fore != efter
    assert "2 %" in efter and "20 %" in efter and "25 %" in efter
    assert "10 %" not in efter


def test_en_spelare_utan_taktik_har_inget_avsnitt():
    from meier.agents.strategic import StrategicAgent


    spelare = StrategicAgent(Role(key="x", name="X", description="", style=""), AgentParams())
    assert "DIN SPELTAKTIK" not in spelare.system_prompt()


def test_llm_spelaren_far_taktiken_i_prompten():
    # Läses ur spelarens egen taktik, så provet tål att taktiken byts.
    klass = type("FalskLLM", (), {"name": "falsk"})
    spelare = make_player("berit", llm=klass())
    prompt = spelare.system_prompt()
    assert "DIN SPELTAKTIK" in prompt
    assert taktik_text(spelare.taktik) in prompt
