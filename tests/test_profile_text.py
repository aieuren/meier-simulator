"""Tester för profilen som prosa: nivåerna ska bli instruktioner, inte stämningar."""

from meier.agents import profile_text
from meier.policy import AgentParams


def test_every_level_has_an_instruction():
    """Fem nivåer per egenskap, och alla ska ha en rad om vad spelaren gör."""
    for tabell in (
        profile_text._FÖRSIKTLIGHET_DO,
        profile_text._STATISTIKTILLTRO_DO,
        profile_text._OFÖRUTSÄGBARHET_DO,
    ):
        assert set(tabell) == set(profile_text._LEVELS)
        assert all(text.strip() for text in tabell.values())


def test_two_levels_do_not_give_the_same_instruction():
    """0,5 och 0,8 försiktighet ska leda till olika drag, inte samma stämning."""
    försiktig = profile_text.describe(AgentParams(försiktighet=0.8))
    orädd = profile_text.describe(AgentParams(försiktighet=0.1))

    assert "SÅ SPELAR DU" in försiktig
    assert "Syna nästan aldrig" in försiktig
    assert "Syna tidigt" in orädd
    assert försiktig != orädd


def test_describe_still_names_the_level_and_the_number():
    text = profile_text.describe(AgentParams(försiktighet=0.5))
    assert "Försiktighet: medel (50 av 100)" in text


def test_opponent_text_gives_the_numbers_not_only_the_words():
    """Bedömaren räknar fram tal. Modellen ska få dem, inte bara en omskrivning."""
    text = profile_text.describe_opponent(
        kind="bluffare",
        call_rate=0.23,
        bluff_rate=0.67,
        call_confidence=0.5,
        bluff_confidence=0.25,
        predictability=0.7,
    )
    assert "synar 23 % av sina svar" in text
    assert "bluffar 67 % av de påståenden som avslöjats" in text
    # Underlaget redovisas per fält: synbilden vilar på fler iakttagelser än
    # bluffbilden, och texten får inte låta dem smitta varandra.
    assert "Underlaget för synbilden är 50 %" in text
    assert "för bluffbilden 25 %" in text
    assert "lätt att läsa" in text


def test_opponent_text_survives_a_missing_assessment():
    text = profile_text.describe_opponent(
        kind="okänd",
        call_rate=None,
        bluff_rate=None,
        call_confidence=0.0,
        bluff_confidence=0.0,
        predictability=None,
    )
    assert "okänd benägenhet att syna" in text
    assert "ingen uppfattning" in text
    assert "%" not in text.split("Underlaget")[0]
