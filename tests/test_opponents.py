"""Tester för den läckagefria motståndarmodellen.

Det viktigaste testet är att modellen aldrig kan lära sig något ur framtiden:
tärningarna får bara komma in via :meth:`OpponentTracker.reveal`, och bara efter
att en syn redan avgjorts. Detta var ett verkligt problem — ``session.py`` loggar
de faktiska tärningarna för varje påstående, och bygger man profilen ur hela loggen
"vet" agenten att ett påstående var en bluff fast ingen kunde veta det än.
"""

import pytest

from meier import reading
from meier.opponents import (
    POOL_STRENGTH,
    TRAITS,
    OpponentProfile,
    OpponentTracker,
    level_band,
)


def test_every_claim_is_counted_with_its_kind():
    tracker = OpponentTracker()
    tracker.observe_claim("a", kind="looked")
    tracker.observe_claim("a", kind="unlooked")
    tracker.observe_claim("a", kind="sent_on")
    tracker.observe_claim("a", kind="full_lap")

    bucket = tracker.stats["a"]
    assert bucket.claims_looked == 1
    assert bucket.claims_unlooked == 1
    assert bucket.claims_sent_on == 1
    assert bucket.claims_full_lap == 1
    ev = tracker.evidence("a")
    assert ev["claims_sent_on"] == 1


def test_bluff_estimate_defaults_to_global_before_any_reveal():
    tracker = OpponentTracker()
    tracker.observe_claim("a", kind="looked")
    assert tracker.bluff_estimate("a") == tracker.prior_q


def test_bluff_estimate_uses_only_revealed_claims():
    tracker = OpponentTracker()
    # Fyra synliga påståenden, men bara ett avslöjat — och det var en bluff.
    for _ in range(4):
        tracker.observe_claim("a", kind="looked")
    tracker.reveal("a", was_bluff=True, kind="looked", claim=41)
    # Ett avslöjat påstående som var en bluff höjer tron över förhandstron:
    # (1 + 4*START_BLUFF_LEVEL) / (1 + 4) > START_BLUFF_LEVEL för alla START_BLUFF_LEVEL > 0.
    assert tracker.bluff_estimate("a") > tracker.prior_q
    assert tracker.stats["a"].revealed_total == 1


def test_reveal_of_truth_lowers_estimate():
    tracker = OpponentTracker()
    tracker.reveal("a", was_bluff=False, kind="looked", claim=41)
    assert tracker.bluff_estimate("a") < tracker.prior_q


def test_bluff_ratio_is_one_without_data():
    tracker = OpponentTracker()
    assert tracker.bluff_ratio("okand") == 1.0


def test_bluff_ratio_tracks_a_serial_bluffer():
    # Bordet behöver en motvikt, annars är den ende spelaren själva bordets nivå.
    tracker = OpponentTracker()
    for _ in range(10):
        tracker.reveal("b", was_bluff=False, kind="looked", claim=41)
    for _ in range(10):
        tracker.reveal("a", was_bluff=True, kind="looked", claim=41)
    assert tracker.bluff_ratio("a") > 1.0


def test_effective_prior_starts_from_the_dice():
    from meier.policy import CALL_ODDS

    tracker = OpponentTracker()
    for _ in range(10):
        tracker.reveal("a", was_bluff=True, kind="looked", claim=41)
    # reading = 0 ska ge bordets nivå, oavsett motståndare. Utan facit på nivån
    # är den tärningarna, och där facit finns har den flyttats uppåt.
    for claim in (21, 64):
        # Taket på 0,95 gäller även förhandstron, så Meier landar strax under
        # tärningarnas 0,97.
        assert tracker.effective_prior(claim, "a", opponent_profiling=0.0) == pytest.approx(
            min(0.95, CALL_ODDS[claim].p_win)
        )
    assert tracker.effective_prior(41, "a", opponent_profiling=0.0) > CALL_ODDS[41].p_win


def test_effective_prior_scales_relative_not_absolute():
    tracker = OpponentTracker()
    # "b" ger bordet en motvikt. Annars är "a" själv bordets nivå, och då finns
    # ingen skillnad att skala.
    for _ in range(10):
        tracker.reveal("b", was_bluff=False, kind="looked", claim=41)
    for _ in range(10):
        tracker.reveal("a", was_bluff=True, kind="looked", claim=41)
    # Skalan är relativ: en spelare utan facit får bordets nivå, en känd bluffare
    # får mer, och taket håller emot även när urvalet är litet.
    ärlig = tracker.effective_prior(41, "b", opponent_profiling=1.0)
    bluffare = tracker.effective_prior(41, "a", opponent_profiling=1.0)
    assert bluffare > ärlig
    assert bluffare <= 0.95
    utan = tracker.effective_prior(41, "okänd", opponent_profiling=1.0)
    assert utan == pytest.approx(tracker.level_bluff_rate(41))


def test_give_up_rate_counts_passes():
    tracker = OpponentTracker()
    tracker.observe_decision("a", "skicka")
    tracker.observe_decision("a", "skicka")
    tracker.observe_decision("a", "syna")
    assert tracker.give_up_rate("a") == 2 / 3


def test_give_up_rate_is_none_without_decisions():
    tracker = OpponentTracker()
    assert tracker.give_up_rate("okand") is None


def test_call_outcome_is_attributed_to_the_caller():
    tracker = OpponentTracker()
    tracker.record_call_outcome("a", won=True)
    tracker.record_call_outcome("a", won=False)
    assert tracker.stats["a"].calls_won == 1


def test_sent_on_claims_get_facit_and_weigh_half():
    tracker = OpponentTracker()
    tracker.observe_claim("a", kind="sent_on")
    tracker.reveal("a", was_bluff=True, kind="sent_on", claim=41)

    ev = tracker.evidence("a")
    assert ev["claims_sent_on"] == 1
    assert ev["revealed_sent_on"] == 1
    assert ev["bluffs_sent_on"] == 1
    assert reading.bluff_rate(ev) == pytest.approx(1.0)


def test_full_lap_facit_is_counted_but_weighs_nothing():
    tracker = OpponentTracker()
    tracker.observe_claim("a", kind="full_lap")
    tracker.reveal("a", was_bluff=True, kind="full_lap", claim=41)

    ev = tracker.evidence("a")
    assert ev["revealed_full_lap"] == 1
    assert ev["bluffs_full_lap"] == 1
    assert reading.bluff_rate(ev) is None
    assert tracker.bluff_estimate("a") == tracker.prior_q


def test_facit_is_also_counted_per_claim_level():
    tracker = OpponentTracker()
    tracker.reveal("a", was_bluff=True, kind="looked", claim=41)
    tracker.reveal("a", was_bluff=False, kind="looked", claim=41)
    tracker.reveal("a", was_bluff=True, kind="sent_on", claim=64)

    ev = tracker.evidence("a")
    assert ev["revealed_by_level"][41] == {"looked": 2}
    assert ev["bluffs_by_level"][41] == {"looked": 1}
    assert ev["revealed_by_level"][64] == {"sent_on": 1}
    assert ev["bluffs_by_level"][64] == {"sent_on": 1}


# -- Bandvis skattning -------------------------------------------------------

def test_bands_follow_rank_not_the_printed_number():
    """21 är högst och 31 lägst, så bandet kan inte läsas ur siffrorna."""
    assert level_band(21) == 3  # Meier
    assert level_band(31) == 0  # lägst
    # Ett par slår alla singlar, så 66 hör till samma band som 65 — inte till
    # ett högre, fast 66 är ett större tal.
    assert level_band(66) == level_band(65)


def test_a_player_without_facit_in_a_band_gets_the_tables_rate():
    """Utan egna facit i bandet får bilden inte hitta på något om spelaren."""
    tracker = OpponentTracker()
    for _ in range(10):
        tracker.reveal("granne", was_bluff=True, kind="looked", claim=41)
    assert tracker.player_bluff_rate("okand", 41) == pytest.approx(
        tracker.band_bluff_rate(41)
    )
    assert tracker.bluff_ratio_at(41, "okand") == pytest.approx(1.0)


def test_band_pooling_pulls_part_of_the_way_not_all_of_it():
    """Två facit får flytta talet en bit, inte hela vägen till spelarens egen frekvens."""
    tracker = OpponentTracker()
    for _ in range(10):
        tracker.reveal("granne", was_bluff=False, kind="looked", claim=41)
    for _ in range(2):
        tracker.reveal("bluffare", was_bluff=True, kind="looked", claim=41)

    base = tracker.band_bluff_rate(41)
    tal = tracker.player_bluff_rate("bluffare", 41)
    assert base < tal < 1.0
    # Med två egna facit väger de 2/(2+6) av talet — inte allt.
    förväntat = (2 + POOL_STRENGTH * base) / (2 + POOL_STRENGTH)
    assert tal == pytest.approx(förväntat)


def test_pooling_lets_a_thoroughly_caught_player_move_the_prior():
    """Många egna facit ska väga tyngre än få."""
    få = OpponentTracker()
    många = OpponentTracker()
    for _ in range(10):
        få.reveal("granne", was_bluff=False, kind="looked", claim=41)
        många.reveal("granne", was_bluff=False, kind="looked", claim=41)
    få.reveal("a", was_bluff=True, kind="looked", claim=41)
    for _ in range(10):
        många.reveal("a", was_bluff=True, kind="looked", claim=41)
    assert många.player_bluff_rate("a", 41) > få.player_bluff_rate("a", 41)


def test_bluff_factor_uses_the_band_rate_without_damping_again():
    """Bandtalet är poolat redan; att dämpa det igen vore att räkna urvalet två gånger."""
    tracker = OpponentTracker()
    for _ in range(8):
        tracker.reveal("högt", was_bluff=True, kind="looked", claim=21)
    band = level_band(21)
    profile = OpponentProfile(
        bluff_rate=0.1,
        bluff_by_band={band: 0.9},
        bluff_confidence=0.2,
    )
    assert tracker.bluff_factor(profile, claim=21) == pytest.approx(
        0.9 / tracker.band_bluff_rate(21)
    )


def test_a_missing_band_falls_back_to_her_rate_across_all_levels():
    """Utan facit i bandet flyttar hennes tal med, men dämpat av konfidensen."""
    tracker = OpponentTracker()
    for _ in range(8):
        tracker.reveal("granne", was_bluff=False, kind="looked", claim=41)
    for _ in range(8):
        tracker.reveal("bluffare", was_bluff=True, kind="looked", claim=41)

    profil = tracker.statistical_profile("bluffare")
    assert level_band(61) not in profil.bluff_by_band  # inga facit där
    kvot = profil.bluff_rate / tracker.table_bluff_rate()
    assert tracker.bluff_factor(profil, claim=61) == pytest.approx(
        1.0 + profil.bluff_confidence * (max(0.25, min(4.0, kvot)) - 1.0)
    )


def test_confidence_is_the_weight_pooling_gives_the_player():
    """Samma tal styr både hur mycket spelaren får flytta tron och hur säker bilden är."""
    tracker = OpponentTracker()
    for _ in range(3):
        tracker.reveal("a", was_bluff=True, kind="looked", claim=41)
    assert tracker.bluff_confidence("a") == pytest.approx(3 / (3 + POOL_STRENGTH))
    assert tracker.bluff_confidence("okand") == 0.0


def test_a_full_lap_reveal_says_nothing_and_does_not_raise_confidence():
    """Den som måste höja har inte valt sitt påstående; facit väger noll."""
    tracker = OpponentTracker()
    for _ in range(5):
        tracker.reveal("a", was_bluff=True, kind="full_lap", claim=41)
    assert tracker.bluff_confidence("a") == 0.0


# -- Gissningar om egenskaperna, en i taget ---------------------------------

def _svar(tracker, spelare, *, synar, passar, claim, holder="axel"):
    """Låt en spelare svara ``synar`` gånger och ``passar`` gånger på samma påstående."""
    for _ in range(synar):
        tracker.observe_decision(spelare, "syna", claim=claim, holder=holder)
    for _ in range(passar):
        tracker.observe_decision(spelare, "skicka", claim=claim, holder=holder)


def test_caution_guess_reads_who_calls_more_than_the_table():
    """Den som synar mer än bordet verkar oräddare, den som synar mindre fegare."""
    tracker = OpponentTracker()
    _svar(tracker, "våghals", synar=8, passar=0, claim=41)
    _svar(tracker, "fegis", synar=1, passar=7, claim=41)
    assert tracker.caution_guess("våghals") < tracker.caution_guess("fegis")
    assert tracker.caution_guess("okand") is None


def test_statistics_trust_guess_sees_whether_she_follows_the_dice():
    """En som synar de starka påståendena följer tärningarna; en som lägger sig går på bordet."""
    tärningarna = OpponentTracker()
    _svar(tärningarna, "tärningarna", synar=4, passar=0, claim=41)   # lågt band
    _svar(tärningarna, "tärningarna", synar=4, passar=0, claim=21)   # högsta bandet
    bordet = OpponentTracker()
    _svar(bordet, "bordet", synar=4, passar=0, claim=41)
    _svar(bordet, "bordet", synar=0, passar=4, claim=21)

    assert tärningarna.statistics_trust_guess("tärningarna") == 1.0
    assert bordet.statistics_trust_guess("bordet") == 0.0


def test_statistics_trust_guess_measures_against_the_dice():
    """Gissningen mäts mot vad tärningarna säger, inte mot bordets vanor.

    Tärningarna säger att ett starkt påstående är falskt i drygt åtta fall av
    tio. Den som synar ett av åtta ligger långt under det och går på bordet; den
    som synar alla ligger över och följer tärningarna fullt ut.
    """
    tracker = OpponentTracker()
    _svar(tracker, "följer", synar=8, passar=0, claim=21)
    _svar(tracker, "bordet", synar=1, passar=7, claim=21)

    assert tracker.statistics_trust_guess("följer") == 1.0
    assert tracker.statistics_trust_guess("bordet") < 0.2


def test_statistics_trust_guess_keeps_quiet_until_the_strong_claims_are_seen():
    """Har hon bara mött svaga påståenden finns inget att läsa av."""
    tracker = OpponentTracker()
    _svar(tracker, "a", synar=6, passar=0, claim=41)
    assert tracker.statistics_trust_guess("a") is None


def test_unpredictability_guess_is_how_much_she_varies():
    """Samma svar varje gång är lätt att läsa; blandade svar är det inte."""
    enkelspårig = OpponentTracker()
    _svar(enkelspårig, "enkelspårig", synar=6, passar=0, claim=41)
    blandad = OpponentTracker()
    _svar(blandad, "blandad", synar=3, passar=0, claim=41)
    blandad.observe_decision("blandad", "skicka", claim=41, holder="axel")
    blandad.observe_decision("blandad", "slå", claim=41, holder="axel")

    assert enkelspårig.unpredictability_guess("enkelspårig") == 0.0
    assert blandad.unpredictability_guess("blandad") > 0.5


def test_opponent_profiling_guess_sees_who_she_calls():
    """Synar hon en motståndare men inte en annan spelar hon mot människan, inte korten."""
    olika = OpponentTracker()
    _svar(olika, "olik", synar=4, passar=0, claim=41, holder="axel")
    _svar(olika, "olik", synar=0, passar=4, claim=41, holder="berit")
    lika = OpponentTracker()
    _svar(lika, "lika", synar=2, passar=2, claim=41, holder="axel")
    _svar(lika, "lika", synar=2, passar=2, claim=41, holder="berit")

    assert olika.opponent_profiling_guess("olik") > 0.5
    assert lika.opponent_profiling_guess("lika") == 0.0


def test_opponent_profiling_guess_needs_more_than_one_opponent():
    """Har hon bara mött en spelare finns ingen skillnad att se."""
    tracker = OpponentTracker()
    _svar(tracker, "a", synar=5, passar=0, claim=41)
    assert tracker.opponent_profiling_guess("a") is None


def test_every_guess_is_left_out_when_nothing_points_anywhere():
    """Utan underlag gissas ingenting — fältet saknas i stället för att vara 0,5."""
    tracker = OpponentTracker()
    assert tracker.guess_all("okand") == {}
    for trait in TRAITS:
        assert tracker.guess(trait, "okand") is None


def test_an_unknown_trait_is_refused():
    with pytest.raises(ValueError):
        OpponentTracker().guess("tur", "a")


def test_describe_traits_puts_the_guesses_in_words():
    profil = OpponentProfile(
        guessed={"caution": 0.8, "statistics_trust": 0.7},
        source="statistik",
    )
    text = profil.describe_traits()
    assert text.startswith("Hon ")
    assert "försiktighet 80 %" in text
    assert "statistiktilltro 70 %" in text
    # Egenskaper som inte är gissade nämns inte alls.
    assert "oförutsägbarhet" not in text
    assert OpponentProfile().describe_traits() == ""
