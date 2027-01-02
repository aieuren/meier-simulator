"""Tester för motståndarbedömaren: LLM:en tolkar, sekreteraren bokför.

Två saker är viktiga att låsa fast:

- **Bedömaren ser bara offentligt spel.** Sammanställningen som skickas till
  modellen får inte innehålla motståndarens verkliga parametrar eller dolda
  tärningar.
- **Utan LLM räknar sekreteraren.** Bedömaren faller då tillbaka på
  sekreterarens aritmetik, så en serie med båda brytarna av går att köra.
- **En vald LLM som inte svarar fäller matchen.** Ingen tyst formel får ta
  över en bedömning som var beställd av modellen, för då skulle protokollet visa
  en bedömning som aldrig gjordes.
"""

from dataclasses import dataclass, field

import pytest

from meier import rules
from meier.llm import LLMError
from meier.agents.reader import OpponentReader, make_reader
from meier.agents.roster import make_player, make_players
from meier import reading
from meier.opponents import START_BLUFF_LEVEL, OpponentProfile, OpponentTracker


@dataclass
class FakeLLM:
    """Låtsas-LLM som svarar med ett förutbestämt JSON-objekt.

    Räknar anropen, så testerna kan visa att profilen cachas och inte räknas om
    vid varje beslut.
    """

    confidence: float = 0.8
    calls: int = field(default=0, init=False)
    last_user: str = field(default="", init=False)

    def complete(self, system: str, user: str, *, json_mode: bool = False) -> str:
        self.calls += 1
        self.last_user = user
        return (
            '{"estimated_call": 0.7, "estimated_bluff": 0.9, '
            '"estimated_predictability": 0.3, "type": "bluffbenägen", '
            '"estimated_försiktighet": 0.2, "estimated_statistiktilltro": 0.8, '
            '"estimated_oförutsägbarhet": 0.4, '
            '"estimated_motståndarkoll": null, '
            f'"confidence": {self.confidence}}}'
        )


class BrokenLLM:
    """En LLM som alltid kastar fel. En vald LLM som inte svarar fäller matchen."""

    calls: int = 0

    def complete(self, system: str, user: str, *, json_mode: bool = False) -> str:
        self.calls += 1
        # Så här ser det ut efter LLM-klientens egna omförsök: LLMError.
        raise LLMError("nätverket är nere")


class GarbageLLM:
    """En LLM som svarar med något som inte går att tolka."""

    calls: int = 0

    def complete(self, system: str, user: str, *, json_mode: bool = False) -> str:
        self.calls += 1
        return "jag vet inte riktigt"


def _tracker_with_bluffer() -> OpponentTracker:
    tracker = OpponentTracker()
    for _ in range(6):
        tracker.observe_claim("bluffare", kind="looked")
        tracker.reveal("bluffare", was_bluff=True, kind="looked", claim=41)
    for _ in range(6):
        tracker.observe_decision("bluffare", "syna")
    return tracker


def test_bara_den_som_anvander_bilden_far_en_modell_som_bedomer():
    """Vikten 0 ger en räknande bedömare, oavsett vilken väg som bygger spelaren.

    Appen bygger spelarna på två sätt: cachade när båda kryssen är i, annars
    ombyggda för sessionen. Förut gav de två vägarna olika bedömare åt samma
    spelare, så samma kryss kunde ge olika metod i loggen.
    """
    assert make_reader(weight=0.0, factory=lambda: "klient").llm is None
    assert make_reader(weight=0.42, factory=lambda: "klient").llm == "klient"

    assert make_player("berit", llm="klient").reader.llm is None
    players, _ = make_players(
        ["axel", "berit", "cecilia", "filip"], reader_factory=lambda: "klient"
    )
    assert [p.reader.llm is not None for p in players] == [False, False, True, True]


def _assess(reader: OpponentReader, tracker: OpponentTracker, player: str):
    """Bedöm en motståndare vid ett matchslut, som spelet gör."""
    return reader.assess(tracker, [player])[player]


# -- Profilen ---------------------------------------------------------------

def test_profile_clamps_out_of_range_values():
    # En LLM kan svara vad som helst; profilen får aldrig sprida skräp vidare.
    p = OpponentProfile(
        call_rate=1.7,
        bluff_rate=-0.4,
        predictability=2.0,
        call_confidence=9.0,
        bluff_confidence=-3.0,
        bluff_by_band={0: 1.4, 3: -0.2},
    )
    assert p.call_rate == 1.0
    assert p.bluff_rate == 0.0
    assert p.predictability == 1.0
    assert p.call_confidence == 1.0
    assert p.bluff_confidence == 0.0
    assert p.bluff_by_band == {0: 1.0, 3: 0.0}


def test_profile_survives_garbage_from_the_model():
    # Skräp blir okänt, inte en påhittad siffra. Bara riktiga tal klipps.
    p = OpponentProfile(
        call_rate="mycket", bluff_rate=None, bluff_confidence=float("nan")
    )
    assert p.call_rate is None
    assert p.bluff_rate is None
    # NaN och skräp blir mittenvärdet, precis som för de andra talen.
    assert p.bluff_confidence == 0.5
    q = OpponentProfile(call_rate=1.7, bluff_rate=-0.4)
    assert q.call_rate == 1.0 and q.bluff_rate == 0.0


# -- Sekreterarens underlag -------------------------------------------------

def test_summary_weighs_claims_without_a_look_half():
    """Samma historik ska dömas lika i båda spåren.

    Ett påstående utan att titta vägs halvt: spelaren visste inte om det stämde.
    hälften, och då måste sammanställningen till modellen göra detsamma —
    annars ser modellen en hårdare bluffrekvens än regelspelaren räknar fram ur
    samma historik.
    """
    tracker = OpponentTracker()
    tracker.observe_claim("blandad", kind="looked")
    tracker.reveal("blandad", was_bluff=True, kind="looked", claim=41)
    tracker.observe_claim("blandad", kind="unlooked")
    tracker.reveal("blandad", was_bluff=False, kind="unlooked", claim=41)

    ev = tracker.evidence("blandad")
    assert ev["revealed"] == 2
    assert ev["revealed_unlooked"] == 1
    assert ev["bluff_rate"] == pytest.approx(0.5)
    assert reading.bluff_rate(ev) == pytest.approx(2 / 3)

    llm = FakeLLM()
    _assess(OpponentReader(llm=llm), tracker, "blandad")
    assert "efter titt: 1, utan titt: 1" in llm.last_user
    assert "0.67" in llm.last_user


def test_evidence_is_public_only():
    tracker = _tracker_with_bluffer()
    ev = tracker.evidence("bluffare")
    assert ev["revealed"] == 6
    assert ev["revealed_bluffs"] == 6
    assert ev["bluff_rate"] == 1.0
    assert ev["call_rate"] == 1.0
    # Inga fält läcker motståndarens interna parametrar eller bedömarens omdöme.
    assert not {"försiktighet", "statistiktilltro", "oförutsägbarhet", "motståndarkoll"} & set(ev)
    assert not {"kind", "call_confidence", "predictability"} & set(ev)


def test_evidence_is_empty_for_unknown_player():
    tracker = OpponentTracker()
    ev = tracker.evidence("okänd")
    assert ev["revealed"] == 0
    assert ev["bluff_rate"] is None
    assert not tracker.has_evidence("okänd")


# -- Bedömaren med LLM --------------------------------------------------------

def test_reader_uses_the_llm_when_available():
    tracker = _tracker_with_bluffer()
    llm = FakeLLM()
    reader = OpponentReader(llm=llm)
    profile = _assess(reader, tracker, "bluffare")
    assert llm.calls == 1
    assert profile.source == "llm"
    assert profile.kind == "bluffbenägen"
    assert profile.bluff_rate == 0.9
    # Sex facit om just henne väger 6/(6+6) = 0,5. Modellen bad om 0,8, men
    # underlaget sätter taket — en bild får inte vara säkrare än facit medger.
    assert profile.bluff_confidence == pytest.approx(6 / 12)
    # Synbilden vilar på hennes sex svar: 6/(6+6) = 0,5, och modellens 0,8
    # räcker inte för att lyfta den.
    assert profile.call_confidence == pytest.approx(6 / 12)


def test_confidence_is_capped_by_the_evidence_about_that_player():
    """En bild byggd på en enda syn får inte räknas som säker."""
    tracker = OpponentTracker()
    tracker.observe_claim("bluffare", kind="looked")
    tracker.reveal("bluffare", was_bluff=True, kind="looked", claim=41)
    reader = OpponentReader(llm=FakeLLM(confidence=1.0))
    profile = _assess(reader, tracker, "bluffare")
    assert profile.bluff_confidence == pytest.approx(1 / 7)  # 1/(1+6)


def test_confidence_counts_the_players_own_evidence_not_the_tables():
    """Bordets facit ska inte göra bilden av en enskild spelare säkrare.

    Samma antal facit om **henne** ger samma konfidens, hur mycket bordet än
    synat vid sidan om. Det var felet förut: konfidensen räknades på bordets
    total, så en tunn bild kunde se mogen ut.
    """
    tunn = OpponentTracker()
    tunn.observe_claim("bluffare", kind="looked")
    tunn.reveal("bluffare", was_bluff=True, kind="looked", claim=41)
    for _ in range(40):
        tunn.observe_claim("granne", kind="looked")
        tunn.reveal("granne", was_bluff=False, kind="looked", claim=41)
    fyllt = OpponentTracker()
    fyllt.observe_claim("bluffare", kind="looked")
    fyllt.reveal("bluffare", was_bluff=True, kind="looked", claim=41)

    assert tunn.evidence_strength() > fyllt.evidence_strength()
    assert tunn.bluff_confidence("bluffare") == pytest.approx(
        fyllt.bluff_confidence("bluffare")
    )


def test_confidence_grows_as_more_calls_are_revealed():
    """Ju fler synar bordet har facit på, desto säkrare får bilden bli."""
    seen = []
    for reveals in (1, 3, 9):
        tracker = OpponentTracker()
        for _ in range(reveals):
            tracker.observe_claim("bluffare", kind="looked")
            tracker.reveal("bluffare", was_bluff=True, kind="looked", claim=41)
        reader = OpponentReader(llm=FakeLLM(confidence=1.0))
        seen.append(_assess(reader, tracker, "bluffare").bluff_confidence)
    assert seen[0] < seen[1] < seen[2]
    assert seen == sorted(seen)


def test_the_reader_guesses_the_four_traits_one_at_a_time():
    """Modellens gissningar ska hamna i profilen, och bara de som gavs."""
    tracker = _tracker_with_bluffer()
    profile = _assess(OpponentReader(llm=FakeLLM()), tracker, "bluffare")
    assert profile.guessed["försiktighet"] == pytest.approx(0.2)
    assert profile.guessed["statistiktilltro"] == pytest.approx(0.8)
    assert profile.guessed["oförutsägbarhet"] == pytest.approx(0.4)
    # Modellen svarade null om motståndarkollen: då är den inte bedömd.
    assert "motståndarkoll" not in profile.guessed


def test_the_summary_shows_what_she_answered_and_whom_she_met():
    """Bedömaren ska se det en människa ser: vad hon svarade på och mot vem."""
    tracker = OpponentTracker()
    for _ in range(3):
        tracker.observe_decision("bluffare", "syna", claim=41, holder="axel")
        tracker.observe_decision("bluffare", "skicka", claim=21, holder="berit")
    llm = FakeLLM()
    _assess(OpponentReader(llm=llm), tracker, "bluffare")
    assert "Vad hon svarade på" in llm.last_user
    assert "band 0" in llm.last_user
    assert "axel: synade 3 av 3" in llm.last_user
    assert "berit: synade 0 av 3" in llm.last_user


def test_reader_never_sends_hidden_information():
    tracker = _tracker_with_bluffer()
    llm = FakeLLM()
    reader = OpponentReader(llm=llm)
    _assess(reader, tracker, "bluffare")
    # Sammanställningen är räknad ur offentliga händelser — inga dolda tärningar.
    assert "bluffare" in llm.last_user
    assert "tärning" not in llm.last_user.lower()


def test_the_picture_is_locked_until_the_match_is_assessed():
    """Bilden räknas bara om vid ett matchslut, aldrig mitt i en match."""
    tracker = _tracker_with_bluffer()
    llm = FakeLLM()
    reader = OpponentReader(llm=llm, owner="cecilia")

    # Innan matchen är bedömd finns ingen bild alls, hur mycket underlag som helst.
    assert reader.profile(tracker, "bluffare") is None
    assert llm.calls == 0

    _assess(reader, tracker, "bluffare")
    assert llm.calls == 1
    assert reader.profile(tracker, "bluffare").bluff_rate == 0.9

    # Nytt bevis mitt i matchen rör inte bilden.
    tracker.observe_claim("bluffare", kind="looked")
    tracker.reveal("bluffare", was_bluff=False, kind="looked", claim=41)
    assert reader.profile(tracker, "bluffare").bluff_rate == 0.9
    assert llm.calls == 1

    # Nästa matchslut: nytt underlag, ny bild.
    _assess(reader, tracker, "bluffare")
    assert llm.calls == 2


def test_an_unchanged_evidence_does_not_buy_a_new_picture():
    """En motståndare som inte spelat mer får behålla sin bild."""
    tracker = _tracker_with_bluffer()
    llm = FakeLLM()
    reader = OpponentReader(llm=llm, owner="cecilia")
    _assess(reader, tracker, "bluffare")
    _assess(reader, tracker, "bluffare")
    assert llm.calls == 1, "samma underlag ska inte ge ett nytt modellanrop"


def test_reader_asks_nothing_before_there_is_evidence():
    tracker = OpponentTracker()
    llm = FakeLLM()
    reader = OpponentReader(llm=llm)
    profile = _assess(reader, tracker, "okänd")
    assert llm.calls == 0, "inget att tolka: inget anrop"
    assert profile.source == "bordet"
    assert profile.bluff_rate is None, "utan underlag är talet okänt, inte fyra av tio"


# -- Fallback ---------------------------------------------------------------

def test_reader_falls_back_to_statistics_without_llm():
    tracker = _tracker_with_bluffer()
    reader = OpponentReader(llm=None)
    profile = _assess(reader, tracker, "bluffare")
    assert profile.source == "statistik"
    assert profile.bluff_rate > START_BLUFF_LEVEL, "en känd bluffare ska bedömas högre"
    assert profile.bluff_confidence > 0.0


def test_a_broken_read_stops_the_match():
    tracker = _tracker_with_bluffer()
    llm = BrokenLLM()
    reader = OpponentReader(llm=llm)
    # Ingen tyst återgång till aritmetiken: matchen ska bli ett bortfall.
    with pytest.raises(LLMError):
        _assess(reader, tracker, "bluffare")
    assert llm.calls == 1


def test_an_unreadable_answer_stops_the_match():
    tracker = _tracker_with_bluffer()
    reader = OpponentReader(llm=GarbageLLM())
    with pytest.raises(LLMError):
        _assess(reader, tracker, "bluffare")


def test_statistical_profile_is_unknown_without_data():
    # Okänt är inte fyra av tio. Utan underlag sägs ingenting.
    tracker = OpponentTracker()
    profile = tracker.statistical_profile("okänd")
    assert profile.source == "bordet"
    assert profile.bluff_rate is None
    assert profile.call_rate is None


# -- Översättningen till beslut ---------------------------------------------

def test_bluff_factor_is_one_for_a_neutral_profile():
    tracker = OpponentTracker()
    assert tracker.bluff_factor(OpponentProfile()) == 1.0


def test_bluff_factor_grows_with_tendency_and_confidence():
    tracker = OpponentTracker()
    low = tracker.bluff_factor(OpponentProfile(bluff_rate=0.9, bluff_confidence=0.2))
    high = tracker.bluff_factor(OpponentProfile(bluff_rate=0.9, bluff_confidence=1.0))
    assert 1.0 < low < high, "högre konfidens ska ge starkare genomslag"


def test_bluff_factor_is_damped_by_confidence():
    tracker = OpponentTracker()
    # Samma benägenhet, olika konfidens: en osäker gissning får inte slå över tron.
    unsure = tracker.bluff_factor(OpponentProfile(bluff_rate=0.9, bluff_confidence=0.0))
    sure = tracker.bluff_factor(OpponentProfile(bluff_rate=0.9, bluff_confidence=1.0))
    assert unsure == 1.0
    assert sure > unsure


# -- Risk: motståndarens synbenägenhet --------------------------------------

def test_call_factor_is_one_for_a_neutral_profile():
    tracker = OpponentTracker()
    assert tracker.call_factor(OpponentProfile()) == 1.0


def test_call_factor_tracks_calls_not_bluffs():
    """Synbenägenhet handlar om att syna, bluffbenägenhet om att bluffa.

    De får inte blandas: ``call_factor`` ska bara läsa ``call_rate``.
    """
    tracker = OpponentTracker()
    synbenägen = tracker.call_factor(OpponentProfile(call_rate=0.9, bluff_rate=0.1, call_confidence=1.0))
    bluffig = tracker.call_factor(OpponentProfile(call_rate=0.1, bluff_rate=0.9, call_confidence=1.0))
    assert synbenägen > 1.0 > bluffig


def test_call_factor_is_damped_by_confidence():
    tracker = OpponentTracker()
    unsure = tracker.call_factor(OpponentProfile(call_rate=0.9, call_confidence=0.0))
    sure = tracker.call_factor(OpponentProfile(call_rate=0.9, call_confidence=1.0))
    assert unsure == 1.0
    assert sure > unsure


def test_call_tendency_does_not_reach_the_claim():
    """Bedömning av *synbenägenhet* styr inte längre påståendet.

    Den vägen gick via bluffen: en motståndare som synar ofta gjorde bluffen
    dyrare. Utan frivillig bluff finns inget att skala, så påståendet är detsamma
    oavsett hur ofta motståndaren synar. Bedömningen lever kvar i svaren
    (``opponent_q``), inte i påståendet.
    """
    from meier.policy import AgentParams, BasePolicy

    policy = BasePolicy(AgentParams(oförutsägbarhet=0.0))
    for shown in rules.RANKING:
        claim = policy.decide_claim(shown).claim
        assert claim == shown, f"påstod {rules.name(claim)} på {rules.name(shown)}"


def test_call_ratio_is_relative_to_the_table():
    tracker = OpponentTracker()
    from meier.opponents import START_CALL_RATE

    n = 100
    normal_calls = round(n * START_CALL_RATE)
    for _ in range(n):
        tracker.observe_claim("normal", kind="looked")
    for i in range(n):
        tracker.observe_decision("normal", "syna" if i < normal_calls else "skicka")
    for _ in range(n):
        tracker.observe_claim("synare", kind="looked")
    for i in range(n):
        tracker.observe_decision("synare", "syna" if i < 60 else "skicka")
    table = tracker.table_call_rate()
    normal = tracker.call_ratio("normal")
    synare = tracker.call_ratio("synare")
    assert table == pytest.approx(85 / 200), "bordets nivå är bordets egna svar"
    assert normal == pytest.approx(0.25 / table)
    assert synare == pytest.approx(0.60 / table)
    assert synare > normal


def test_read_bluff_tendency_reaches_the_response():
    """Bedömning av *bluffbenägenhet* ska styra svaren, inte bara räknas ut.

    Det är den väg som finns kvar sedan den frivilliga bluffen togs bort. Möter
    agenten en notorisk bluffare höjs ``q``, och då blir 61-63 värda att syna.
    Utan bedömning skickas de vidare.
    """
    from meier.agents.base import Role
    from meier.agents.strategic import StrategicAgent
    from meier.policy import AgentParams

    def agent_for(bluff_was_true: bool, motståndarkoll: float = 1.0) -> StrategicAgent:
        # X och Y ger bordet en motvikt: utan den är X själv bordets nivå, och
        # då finns ingen skillnad att läsa.
        tracker = OpponentTracker()
        for name, is_bluff in (("X", not bluff_was_true), ("Y", bluff_was_true)):
            for _ in range(40):
                tracker.observe_claim(name, kind="looked")
                tracker.reveal(name, was_bluff=is_bluff, kind="looked", claim=41)
        role = Role(key="t", name="Test", description="", style="")
        agent = StrategicAgent(
            role,
            AgentParams(försiktighet=0.5, statistiktilltro=0.5, oförutsägbarhet=0.0, motståndarkoll=motståndarkoll),
            tracker=tracker,
        )
        # Bilden görs vid ett matchslut; här är det slutet på "förra matchen".
        agent.assess_opponents(["X", "Y"])
        return agent

    def svar(agent: StrategicAgent, claim: int) -> str:
        return agent.policy.decide_response(
            claim, opponent_q=agent._opponent_prior(claim, "X")
        ).action

    bluffare = agent_for(bluff_was_true=False)
    ärlig = agent_for(bluff_was_true=True)

    # Mot en bluffare blir de höga men inte säkra påståendena värda att syna.
    assert svar(bluffare, 63) == "syna", "läste inte bluffaren"
    assert svar(ärlig, 63) == "skicka", "läste den ärlige som bluffare"

    # Utan bedömning ska de båda svara likadant: bedömningen är det som skiljer.
    utan_bluffare = agent_for(bluff_was_true=False, motståndarkoll=0.0)
    utan_ärlig = agent_for(bluff_was_true=True, motståndarkoll=0.0)
    assert svar(utan_bluffare, 63) == svar(utan_ärlig, 63), (
        "bedömning påverkade trots motståndarkoll=0.0"
    )


def test_predictability_scales_how_much_reading_is_trusted():
    """Hur mycket en bedömning får styra beror på hur läsbar motståndaren är.

    ``motståndarkoll`` är spelarens skicklighet. ``predictability`` är motståndarens
    läsbarhet. De verkar tillsammans: en skicklig bedömare har ingen nytta av sin
    skicklighet mot en motståndare som byter spel hela tiden.
    """
    from meier.opponents import OpponentProfile, OpponentTracker

    tracker = OpponentTracker()

    def trust(motståndarkoll: float, predictability: float | None) -> float:
        p = OpponentProfile(predictability=predictability, source="llm")
        return tracker.read_trust(p, motståndarkoll)

    # En svårgenomskådad motståndare ger lägre förtroende än en lätt, vid samma
    # skicklighet.
    assert trust(0.8, 0.1) < trust(0.8, 0.5) < trust(0.8, 0.9)
    # Utan skicklighet hjälper ingen läsbarhet.
    assert trust(0.0, 0.9) == 0.0
    # 0,5 är mittpunkten och ger exakt skickligheten tillbaka.
    assert trust(0.7, 0.5) == 0.7
    # En omätt förutsägbarhet ska inte ändra något alls.
    assert trust(0.7, None) == 0.7


def test_an_unmeasured_predictability_leaves_the_old_behaviour_alone():
    """Regression: ``None`` får inte tyst ändra hur mycket bedömningen väger."""
    from meier.opponents import OpponentProfile, OpponentTracker
    from meier.policy import START_BLUFF_LEVEL

    tracker = OpponentTracker()
    profile = OpponentProfile(bluff_rate=0.9, predictability=None, bluff_confidence=0.8, source="llm")
    factor = tracker.bluff_factor(profile)

    for motståndarkoll in (0.2, 0.5, 0.9):
        ny = START_BLUFF_LEVEL * (1.0 + tracker.read_trust(profile, motståndarkoll) * (factor - 1.0))
        gammal = START_BLUFF_LEVEL * (1.0 + motståndarkoll * (factor - 1.0))
        assert abs(ny - gammal) < 1e-12


def test_a_readable_opponent_moves_the_belief_more_than_an_unreadable_one():
    """Förutsägbarheten ska synas i ett faktiskt beslut, inte bara i en formel."""
    from meier.agents.strategic import StrategicAgent
    from meier.agents.base import Role
    from meier.opponents import OpponentProfile, OpponentTracker
    from meier.policy import AgentParams

    class FixedReader:
        """Bedömare som alltid ger samma profil, så bara predictability varierar."""

        def __init__(self, predictability):
            self.predictability = predictability

        def profile(self, tracker, player):
            return OpponentProfile(
                bluff_rate=0.95,
                predictability=self.predictability,
                call_confidence=1.0,
                bluff_confidence=1.0,
                kind="bluffbenägen",
                source="llm",
            )

    tracker = OpponentTracker()
    role = Role(key="t", name="Test", description="", style="")
    params = AgentParams(försiktighet=0.5, statistiktilltro=0.5, oförutsägbarhet=0.0, motståndarkoll=0.9)

    def prior_for(predictability):
        agent = StrategicAgent(role, params, tracker=tracker, reader=FixedReader(predictability))
        return agent._opponent_prior(52, "X")

    oläsbar = prior_for(0.0)
    läsbar = prior_for(1.0)
    assert läsbar > oläsbar, "en lätt att genomskåda bluffare ska höja tron mer än en svår"


def test_decision_variety_separates_a_machine_from_a_varied_player():
    """Ett spel som alltid gör samma sak ska mätas som mer förutsägbart."""
    from meier.opponents import VARIETY_MIN_DECISIONS, OpponentTracker

    enkelspårig = OpponentTracker()
    for _ in range(VARIETY_MIN_DECISIONS):
        enkelspårig.observe_decision("A", "syna")

    varierad = OpponentTracker()
    for action in ("syna", "slå", "skicka", "syna"):
        varierad.observe_decision("B", action)

    assert enkelspårig.decision_variety("A") == 0.0
    # En som alltid gör samma sak ska hamna i toppen av skalan.
    assert enkelspårig.predictability_from_variety("A") == 1.0
    assert varierad.decision_variety("B") > enkelspårig.decision_variety("A")
    assert varierad.predictability_from_variety("B") < 1.0
    # För tunt underlag ger inget värde, inte en gissning.
    tunt = OpponentTracker()
    tunt.observe_decision("C", "syna")
    assert tunt.decision_variety("C") is None
    assert tunt.predictability_from_variety("C") is None


def test_variety_is_centred_on_the_table_normal():
    """En helt vanlig spelare ska hamna nära mitten, inte på "svår att läsa".

    Första versionen använde ``1 - variety``. Eftersom entropin nästan alltid
    ligger på 0,8–1,0 blev varje normal spelare "svår att läsa" — måttet blev en
    konstant som dämpade all bedömning lika mycket. Nu centreras det mot
    ``START_VARIETY``, och då ska en typisk spelare landa kring 0,5.
    """
    from meier.opponents import START_VARIETY, OpponentTracker

    def tracker_with(variety_level: str) -> OpponentTracker:
        t = OpponentTracker()
        if variety_level == "normal":
            # Ungefär bordets vanliga fördelning: mycket "slå", en del "syna".
            for _ in range(10):
                t.observe_decision("X", "slå")
            for _ in range(4):
                t.observe_decision("X", "syna")
        elif variety_level == "jämn":
            for a in ("slå", "skicka", "syna") * 6:
                t.observe_decision("X", a)
        return t

    normal = tracker_with("normal").predictability_from_variety("X")
    jämn = tracker_with("jämn").predictability_from_variety("X")

    assert normal is not None and jämn is not None
    # Normalspelaren ligger i mittbandet, inte i botten.
    assert 0.25 <= normal <= 0.75, f"normalspelare hamnade på {normal:.2f}"
    # En som sprider sina val jämnt är svårare att läsa än en med ett tydligt mönster.
    assert jämn < normal
    assert 0.0 <= jämn <= 1.0 and 0.0 <= normal <= 1.0
    # Utgångsvärdet ska vara ett rimligt mittband, inte 0 eller 1.
    assert 0.5 < START_VARIETY < 1.0


def test_summary_gives_the_model_a_reference_point():
    """Modellen ska veta vad en *vanlig* synfrekvens är, inte läsa den som noll."""
    from meier.opponents import START_CALL_RATE

    tracker = _tracker_with_bluffer()
    llm = FakeLLM()
    reader = OpponentReader(llm=llm)
    _assess(reader, tracker, "bluffare")
    # Referenspunkten ska komma ur konstanten, inte ur en siffra skriven i prompten.
    assert f"{START_CALL_RATE:.0%}" in llm.last_user
    # Och modellen ska svara med andelen själv, inte med en avvikelse från den.
    assert "avvikelse" in llm.last_user.lower()


# -- Klartext för människan --------------------------------------------------

def test_profile_describe_has_words_and_numbers():
    from meier.opponents import OpponentProfile

    p = OpponentProfile(
        kind="bluffbenägen", call_rate=0.7, bluff_rate=0.9,
        call_confidence=0.7, bluff_confidence=0.7, source="llm"
    )
    text = p.describe()
    assert "bluffbenägen" in text.lower()
    assert "bluffar" in text
    # Siffrorna står kvar i parentesen så beskrivningen går att kontrollera.
    assert "90 %" in text and "70 %" in text


def test_profile_describe_says_when_there_is_no_picture():
    from meier.opponents import OpponentProfile

    assert "Ingen bild" in OpponentProfile().describe()


def test_an_unmeasured_predictability_is_not_reported_as_a_trait():
    """Ett värde som ingen satt ska sägas vara omätt, inte påstås vara "medel".

    ``predictability`` var tidigare 0,5 som standard. Det hamnade i bandet
    "ganska förutsägbar", så en profil utan någon bedömning alls läste som en
    iakttagelse. Nu är standardvärdet ``None`` och texten säger det rakt ut.
    """
    from meier.opponents import OpponentProfile

    p = OpponentProfile(
        call_rate=0.3,
        bluff_rate=0.5,
        kind="okänd",
        call_confidence=0.15,
        bluff_confidence=0.15,
        source="statistik",
    )
    assert p.predictability is None
    text = p.describe()
    assert "ej bedömd" in text
    assert "ganska förutsägbar" not in text
    assert p.to_dict()["predictability"] is None


def test_a_measured_predictability_still_reads_as_a_trait():
    from meier.opponents import OpponentProfile

    p = OpponentProfile(
        kind="försiktig",
        call_rate=0.7,
        bluff_rate=0.2,
        predictability=0.8,
        call_confidence=0.7,
        bluff_confidence=0.7,
        source="llm",
    )
    assert "mycket förutsägbar" in p.describe()
    assert p.to_dict()["predictability"] == 0.8


def test_session_views_show_agents_picture_of_the_others():
    # En spelad match ska rapportera vilka bilder agenterna byggt, i klartext.
    from meier.agents.roster import make_players
    from meier.session import Session

    players, tracker = make_players(["axel", "berit", "cecilia", "david"])
    session = Session.new(players)
    session.tracker = tracker
    session.play_to_end()

    views = session.to_dict()["views"]
    assert views, "minst en agent ska ha en bild"
    # Alla bedömer nu, även den med vikten 0, och bilden syns i vyn. Men den
    # når aldrig spelaren själv: dörren är stängd vid vikten 0.
    assert {v["agent"] for v in views} == {p.name for p in players}
    for player in players:
        if player.params.motståndarkoll == 0.0:
            assert player.opponent_profile("Cecilia") is None
    for v in views:
        assert v["profiles"], "en listad agent ska ha minst en bild"
        for p in v["profiles"]:
            assert p["text"], "bilden ska ha en klartext"
            assert p["profile"]["source"] != "bordet"


def test_describe_params_reads_as_a_character():
    from meier.opponents import describe_params

    cautious = describe_params(0.80, 0.50, 0.20, 0.50)
    bold = describe_params(0.10, 0.50, 0.20, 0.50)
    assert "ndviker risk" in cautious
    assert "ar stora risker" in bold
    # Siffrorna finns kvar i parentesen.
    assert "80 %" in cautious and "10 %" in bold
    # Vikten 0 ska sägas i ord, inte som "0 %".
    assert "bedömer men använder det inte" in describe_params(0.5, 0.5, 0.2, 0.0)


def test_bedomaren_laser_bara_sitt_eget_minne():
    """Två bedömare med olika minne dömer samma historik olika.

    Spelaren var ärlig tre gånger och bluffade två. Utan minne väger allt lika;
    med minne 2 ser bedömaren bara bluffarna, och då är bilden en annan.
    """
    tracker = OpponentTracker()
    for _ in range(3):
        tracker.reveal("spelare", was_bluff=False, kind="looked", claim=41)
    for _ in range(2):
        tracker.reveal("spelare", was_bluff=True, kind="looked", claim=41)

    allt = _assess(OpponentReader(owner="allt"), tracker, "spelare")
    farskt = _assess(OpponentReader(owner="farskt", minne=2), tracker, "spelare")

    assert allt.bluff_rate == pytest.approx(2 / 5)
    assert farskt.bluff_rate == pytest.approx(1.0)


def test_minnet_ror_inte_bordets_rakning():
    """Vyn är till för bedömaren. Bordet minns allt, även efter en kort minne."""
    tracker = OpponentTracker()
    for _ in range(3):
        tracker.reveal("spelare", was_bluff=False, kind="looked", claim=41)
    for _ in range(2):
        tracker.reveal("spelare", was_bluff=True, kind="looked", claim=41)

    vy = tracker.windowed(2)
    assert vy.stats["spelare"].revealed_total == 2
    assert tracker.stats["spelare"].revealed_total == 5
    assert tracker.windowed(None) is tracker


def test_minnet_foljer_med_fran_profilen_till_bedomaren():
    """Profilens ``minne`` ska nå bedömaren, inte stanna i filen."""
    from dataclasses import replace

    from meier.agents.roster import ROSTER, make_rule_player

    david = ROSTER["david"]
    profil = replace(david, params=replace(david.params, minne=7))

    ensam = make_rule_player("david", profile=profil)
    assert ensam.reader.minne == 7

    spelare, _ = make_players(["david"], profiles={"david": profil})
    assert spelare[0].reader.minne == 7
