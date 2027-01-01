"""Tester för den deterministiska policy-kärnan (BASE).

Policyn är spelets "source of truth" för värdering: den avgör vad en agent
påstår, hur den höjer och när den synar. Testerna låser de egenskaper som
motorn och analysen bygger på, särskilt de som höll på att gå förlorade:

- påståendet är alltid lagligt och strikt högre vid höjning,
- svaret på ett påstående har tre lagliga val (syna, skicka, slå) och ingen av dem
  tvingas fram av en regel — bara av värderingen,
- ``caution``, ``statistics_trust``, ``unpredictability`` och ``opponent_profiling`` är de enda
  profilmåtten; bluffandet är ingen parameter,
- den påståendespecifika tron följer den frysta tabellen.
"""

from dataclasses import replace

import pytest

from meier import rules
from meier.agents.roster import ROSTER
from meier.taktik import Tal
from meier.policy import (
    CALL_ODDS,
    OPENING,
    AgentParams,
    BasePolicy,
)


@pytest.fixture
def base():
    return BasePolicy(AgentParams())


@pytest.fixture
def framatblick():
    """En spelare som ser platsen fullt ut.

    Profilen har ``förutseende`` 0 som standard, alltså räknas bara bordets
    synchans. Testerna för platsen slår på talet i stället för att kräva det
    av alla.
    """
    return BasePolicy(AgentParams(förutseende=1.0))


def test_filip_synar_aldrig_meier():
    """Beräknande bär hellre Meier-varvet än betalar för att bli av med det."""
    policy = ROSTER["filip"].policy()
    for q in (0.0, 0.5, 1.0):
        beslut = policy.decide_response(rules.MEIER, opponent_q=q)
        assert beslut.action == "skicka", beslut


# -- Påstående (beslut 1) --------------------------------------------------

def test_claim_is_always_a_valid_value(base):
    for shown in rules.RANKING:
        decision = base.decide_claim(shown)
        assert rules.is_valid_value(decision.claim)


def test_meier_shown_is_claim_as_meier(base):
    decision = base.decide_claim(rules.MEIER)
    assert decision.claim == rules.MEIER


def test_no_voluntary_bluffing():
    """Grundtaktiken bluffar aldrig frivilligt, oavsett profil.

    Den säger vad tärningarna visar. Enda undantaget är när ett högre påstående
    redan ligger: då måste den höja, och höjningen kan bli osann. Det är regeln
    som tvingar fram den, inte ett val. Testet låser att ingen profil smyger in
    en frivillig bluff.
    """
    assert {f.name for f in AgentParams.__dataclass_fields__.values()} == {
        "caution",
        "statistics_trust",
        "unpredictability",
        "opponent_profiling",
        "förutseende",
        "minne",
    }

    for caution in (0.0, 0.5, 1.0):
        for statistics in (0.0, 0.5, 1.0):
            for unpredictability in (0.0, 0.5, 1.0):
                p = BasePolicy(
                    AgentParams(
                        caution=caution,
                        statistics_trust=statistics,
                        unpredictability=unpredictability,
                        opponent_profiling=0.0,
                    )
                )
                for shown in rules.RANKING:
                    claim = p.decide_claim(shown).claim
                    assert claim == shown, (
                        f"caution={caution} statistics={statistics} "
                        f"unpredictability={unpredictability}: visar {rules.name(shown)} "
                        f"men påstår {rules.name(claim)}"
                    )


def test_claim_is_always_the_shown_value_when_legal(base):
    """Påståendet är tärningarnas värde, utan undantag.

    Tidigare jämfördes en bluff mot det sanna påståendets värde. Nu finns ingen
    bluff, så det finns inget att jämföra: varje utfall ger sig självt.
    """
    for shown in rules.RANKING:
        assert base.decide_claim(shown).claim == shown, (
            f"visade {rules.name(shown)} men påstod något annat"
        )


def test_never_claims_below_shown_when_it_could_claim_truth(base):
    # Att påstå under det man ser är aldrig värt något.
    for shown in rules.RANKING:
        assert rules.compare(base.decide_claim(shown).claim, shown) >= 0


# -- Höjning (beslut 2) ----------------------------------------------------

def test_raise_is_strictly_higher(base):
    for claim in rules.RANKING[:-1]:  # 31 är lägst och har alltid högre alternativ
        decision = base.decide_raise(claim)
        if decision.action == "slå":
            assert rules.is_higher(decision.claim, claim)


def test_raise_at_meier_has_no_option_but_call(base):
    # Meier är högst: det finns inget högre påstående.
    decision = base.decide_raise(rules.MEIER)
    assert decision.action in {"syna", "skicka"}


# -- Syn (beslut 3) --------------------------------------------------------

def test_meier_is_worth_calling_until_the_table_shows_it_holds(base):
    # Tärningarna når nästan aldrig upp till Meier, så synen är värd sin risk
    # redan utan inlärning. Det är tärningarna som bär beslutet, inte ett tal.
    from meier.opponents import OpponentTracker

    assert base.decide_call(rules.MEIER).action == "syna"

    # Men om bordet visar att just den här nivån håller, flyttar bilden sig —
    # och då är synen inte längre värd två liv.
    tracker = OpponentTracker()
    beslut = []
    for _ in range(30):
        tracker.reveal("x", was_bluff=False, kind="looked", claim=rules.MEIER)
        learned = tracker.level_bluff_rate(rules.MEIER)
        beslut.append(base.decide_call(rules.MEIER, opponent_q=learned).action)

    assert beslut[-1] == "skicka"
    vändning = beslut.index("skicka")
    assert vändning > 0
    # Och när den har vänt vänder den inte tillbaka.
    assert set(beslut[vändning:]) == {"skicka"}


def test_call_never_invents_a_claim(base):
    for claim in rules.RANKING:
        assert base.decide_call(claim).action in {"syna", "skicka"}


def test_low_claims_are_rarely_called(base):
    # Empirin: påståenden ≤ 54 synas nästan aldrig (0/871 i de gamla loggarna).
    low = [b for b in rules.RANKING if rules.compare(b, 54) < 0]
    called = sum(base.decide_call(b).action == "syna" for b in low)
    assert called == 0


def test_opponent_prior_can_shift_the_call(base):
    # En högre tro på att synen vinner gör att fler påståenden synas.
    claim = 61
    normal = base.decide_call(claim)
    greedy = base.decide_call(claim, opponent_q=0.9)
    assert normal.action == "skicka"
    assert greedy.action == "syna"


# -- Svar: syna, skicka eller slå (beslut 3b) -----------------------------

def test_response_offers_all_three_actions():
    # Alla tre åtgärderna måste vara nåbara. Vilken som väljs beror på profilen
    # och på slumpen, så svepet går över parametrarna i stället för att kräva
    # alla tre hos en enda agent.
    seen = set()
    for caution in (0.0, 0.5, 1.0):
        for statistics in (0.0, 0.5, 1.0):
            policy = BasePolicy(
                AgentParams(caution=caution, statistics_trust=statistics, opponent_profiling=0.0)
            )
            seen |= {policy.decide_response(claim).action for claim in rules.RANKING}
    assert seen == {"syna", "skicka", "slå"}


def test_response_can_shake_when_shaking_is_best():
    # Slaget utan att titta blir det minsta lagliga höjningen, och då är hållarvärdet
    # bättre än att skicka vidare 31.
    calm = BasePolicy(AgentParams(unpredictability=0.0))
    assert calm.decide_response(31).action == "slå"


def test_the_opening_claim_is_believed():
    # Den som öppnar har tittat och kan säga sanningen gratis. Ett högre
    # påstående gör bara synen mer lockande, så en bluff där är sämre än
    # sanningen utan att ge något igen. Bilden är då noll, och svaret blir att
    # skicka vidare i stället för att betala för en syn.
    base = BasePolicy(AgentParams())
    assert base.belief(66, situation=OPENING) == 0.0
    assert base.decide_response(66, situation=OPENING).action == "skicka"
    # Utan situationen svarar tärningarna, precis som förut.
    assert base.belief(66) == CALL_ODDS[66].p_win
    assert base.decide_response(66).action == "syna"


def test_the_opening_belief_is_the_tal():
    # Hur ofta en öppning är en bluff går inte att räkna fram ur tärningarna:
    # nivån är ett fritt val. Det är ett tal, och bastaktiken har det på noll.
    from meier.taktik import Tal

    försiktig = BasePolicy(AgentParams(), tal=Tal())
    assert försiktig.belief(66, situation=OPENING) == 0.0

    misstänksam = BasePolicy(AgentParams(), tal=Tal(bluff_oppning=0.2))
    assert misstänksam.belief(66, situation=OPENING) == 0.2
    assert misstänksam.belief(32, situation=OPENING) == 0.2, "nivån ska inte spela roll"


def test_the_opening_picture_does_not_move_with_the_statistics():
    # Statistiken gäller nivåer, inte öppningar. En spelare som väger bedömningen
    # fullt ut tror ändå på en öppning, för bordet har inget sagt om öppningar.
    bedömare = BasePolicy(AgentParams(statistics_trust=1.0, opponent_profiling=1.0))
    assert bedömare.belief(66, opponent_q=0.9, situation=OPENING) == 0.0


def test_response_meier_is_not_forced_to_call():
    # Meier synas i praktiken, men av ett skäl: att bära påståendet är dyrt
    # (hållarvärde −0,92 liv). Ingen regel hindrar att det skickas vidare.
    # Om hållarvärdet vore högt ska valet falla på "skicka" — det bevisar att
    # tvånget är borta och att bara EV-kurvan styr.
    class GenerousHold(BasePolicy):
        def _hold_value(self, claim: int, q: float, **kw) -> float:
            return 5.0

    assert GenerousHold(AgentParams()).decide_response(rules.MEIER).action == "skicka"
    assert BasePolicy(AgentParams()).decide_response(rules.MEIER).action == "syna"


def test_response_never_invents_a_claim(base):
    for claim in rules.RANKING:
        decision = base.decide_response(claim)
        assert decision.action in {"syna", "skicka", "slå"}
        assert decision.claim is None


def test_response_picks_the_best_available_option():
    # Slå får bara väljas när det faktiskt är bäst av de tre. Slumpen stängs av
    # här: testet mäter värderingen, inte variationen.
    base = BasePolicy(AgentParams(unpredictability=0.0))
    for claim in rules.RANKING:
        decision = base.decide_response(claim)
        hold = base._hold_value(claim, base.belief(claim))
        if decision.action == "slå":
            raise_claim = base.decide_raise(claim)
            assert raise_claim.action == "slå"
            assert base._hold_value(
                raise_claim.claim, base.belief(raise_claim.claim)
            ) >= hold


# -- Fullt varv utan syn (beslut 4) -------------------------------------------

def test_forced_choice_is_titta_or_unseen(base):
    # Vid Meier finns inget högre påstående: motorn slår om och startar en ny
    # omgång utan att fråga, så valet gäller bara påståenden som går att höja.
    for claim in rules.RANKING:
        if rules.is_meier(claim):
            continue
        assert base.decide_full_lap(claim).action in {"titta", "unseen"}


def test_forced_choice_follows_unpredictability():
    import random

    calm = BasePolicy(AgentParams(unpredictability=0.0))
    assert calm.decide_full_lap(54).action == "titta"

    bold = BasePolicy(AgentParams(unpredictability=1.0))
    seen = {bold.decide_full_lap(54).action for _ in range(40)}
    assert "unseen" in seen, "en oförutsägbar profil ska ibland påstå utan att titta"


def test_shake_can_decline_the_look():
    """Även ett slag på någon annans påstående får avstå titten."""
    bold = BasePolicy(AgentParams(unpredictability=1.0))
    sedda = {bold.decide_shake(54).action for _ in range(40)}
    assert "unseen" in sedda, "en oförutsägbar profil ska ibland avstå titten vid slag"
    assert "titta" in sedda, "den ska inte avstå varje gång"


def test_shake_and_full_lap_ask_the_same_place():
    """Båda lägena följer :meth:`avstår_titten`, inte var sin regel."""

    class _Avstår(BasePolicy):
        def avstår_titten(self) -> bool:
            return True

    class _Tittar(BasePolicy):
        def avstår_titten(self) -> bool:
            return False

    for claim in rules.RANKING:
        assert _Avstår(AgentParams()).decide_shake(claim).action == "unseen"
        assert _Tittar(AgentParams()).decide_shake(claim).action == "titta"
        if not rules.is_meier(claim):
            assert _Avstår(AgentParams()).decide_full_lap(claim).action == "unseen"
            assert _Tittar(AgentParams()).decide_full_lap(claim).action == "titta"


def test_utan_oforutsagbarhet_tittar_spelaren_alltid():
    """Noll oförutsägbarhet ska ge titt i båda lägena, varje gång."""
    calm = BasePolicy(AgentParams(unpredictability=0.0))
    for claim in rules.RANKING:
        for _ in range(5):
            assert calm.decide_shake(claim).action == "titta"
            if not rules.is_meier(claim):
                assert calm.decide_full_lap(claim).action == "titta"


# -- Den påståendespecifika tron -------------------------------------------

def test_bluff_level_is_a_sane_chosen_value():
    from meier.policy import START_BLUFF_LEVEL

    assert 0.0 < START_BLUFF_LEVEL < 1.0


def test_belief_follows_the_dice_before_any_evidence():
    # Utan bedömning svarar tärningarna: tron är hur ofta de inte når upp.
    policy = BasePolicy(AgentParams())
    for claim in rules.RANKING:
        assert policy.belief(claim) == pytest.approx(CALL_ODDS[claim].p_win)
    # Alltså stiger den med påståendet i stället för att vara platt.
    assert policy.belief(31) < policy.belief(64) < policy.belief(rules.MEIER)


def test_statistics_trust_puts_the_dice_first():
    """1 betyder bara tärningarna, 0 bara bilden från bordet.

    Motståndarskattningen får flytta tron bara i den mån tilltron lämnar plats:
    den som litar helt på tärningarna lyssnar inte på bordet alls, och den som
    inte litar på dem alls hör inget annat än bordet.
    """
    tärningar = CALL_ODDS[64].p_win
    bild = 0.05
    lyssnar_inte = BasePolicy(AgentParams(statistics_trust=1.0)).belief(64, opponent_q=bild)
    halvt = BasePolicy(AgentParams(statistics_trust=0.5)).belief(64, opponent_q=bild)
    bara_bilden = BasePolicy(AgentParams(statistics_trust=0.0)).belief(64, opponent_q=bild)

    assert lyssnar_inte == pytest.approx(tärningar)
    assert bara_bilden == pytest.approx(bild)
    assert halvt == pytest.approx((tärningar + bild) / 2)


def test_a_high_claim_is_more_often_a_bluff_than_a_low_one():
    # Formen kommer ur tärningarna: en syn vinner oftare mot ett högt påstående.
    assert CALL_ODDS[31].p_win < CALL_ODDS[64].p_win < CALL_ODDS[rules.MEIER].p_win


def test_call_odds_break_even_is_sane():
    for claim, odds in CALL_ODDS.items():
        assert 0.0 <= odds.q_star() <= 1.0


# -- Parametervalidering ---------------------------------------------------

def test_params_must_be_in_unit_range():
    for field in ("caution", "statistics_trust", "unpredictability", "opponent_profiling"):
        with pytest.raises(ValueError):
            AgentParams(**{field: 1.5})


def test_baseline_pair_share_every_parameter():
    """Axel och Berit ska bara skilja sig i om de använder LLM."""
    assert ROSTER["axel"].params == ROSTER["berit"].params
    assert ROSTER["axel"].uses_llm is False
    assert ROSTER["berit"].uses_llm is True


def test_each_variant_moves_exactly_one_dimension():
    """Cecilia, David och Elsa ska skilja sig från baslinjen i en dimension var.

    Alla tre använder en motståndarbild. David väger den tyngst av alla, och det
    är avsiktligt: profileringen biter bara genom statistiktilltron, så hans 0,8
    får något att väga mot först när tilltron är låg. Jämförelsen dem emellan
    gäller därför den dimension de skiljer sig i, inte profileringen.
    """
    base = ROSTER["axel"].params
    variants = {key: ROSTER[key].params for key in ("cecilia", "david", "elsa")}
    dimensions = ("caution", "statistics_trust", "unpredictability")

    readings = {v.opponent_profiling for v in variants.values()}
    assert min(readings) > 0.0, f"alla varianter ska använda en bild: {readings}"
    assert readings - {0.5} == {0.8}, f"bara David ska ha den tyngsta bilden: {readings}"
    assert ROSTER["david"].params.opponent_profiling == 0.8

    for key, params in variants.items():
        differs = {
            d for d in dimensions if getattr(params, d) != getattr(base, d)
        }
        assert len(differs) == 1, f"{key} skiljer sig i {differs}, ska vara en"
    skilda = {
        next(d for d in dimensions if getattr(p, d) != getattr(base, d))
        for p in variants.values()
    }
    assert skilda == set(dimensions), "varianterna ska skilja sig i olika dimensioner"


def test_axel_reads_no_opponent():
    assert ROSTER["axel"].params.opponent_profiling == 0.0
    assert ROSTER["berit"].params.opponent_profiling == 0.0


# -- Höjningens längd: två olika beslut, två olika regler ------------------

def test_unseen_raise_is_minimum_without_the_flag():
    """Utan flaggan är slaget utan att titta alltid minsta lagliga höjning.

    Spelaren ser inte tärningarna, så det minsta steget är det säkraste. Det är
    taktikens ``bluffkliv`` som lägger påståendet någon annanstans.
    """
    opts = rules.higher_options(31)
    p = BasePolicy(AgentParams(unpredictability=1.0))
    assert p.decide_raise(31).claim == opts[-1]


def test_tärningslikt_slag_varierar_och_är_alltid_lagligt():
    """Med ``tärning`` dras slagets påstående ur tärningarnas fördelning."""
    opts = rules.higher_options(31)
    claims = set()
    for _ in range(40):
        p = BasePolicy(AgentParams(), bluffkliv="tärning")
        claims.add(p.decide_raise(31).claim)
    assert len(claims) > 1, "höjningen ska variera mellan anrop"
    assert claims <= set(opts), "alla höjningar ska vara lagliga"


def test_forced_raise_is_the_minimal_legal_step():
    """När tärningarna inte täcker ett högre påstående, säg minsta lagliga höjning.

    Det är den enda situationen där grundtaktiken säger något annat än tärningarna
    visar. Den ska alltid ta det minsta steget, oavsett profil.
    """
    for statistics in (0.0, 0.5, 1.0):
        p = BasePolicy(AgentParams(statistics_trust=statistics, unpredictability=0.0))
        for shown in rules.RANKING:
            for previous in rules.RANKING:
                if rules.is_meier(previous):
                    continue  # Meier är högst; inget lagligt påstående finns över det
                if rules.compare(previous, shown) <= 0:
                    continue
                d = p.decide_claim(shown, previous_claim=previous)
                assert d.claim == rules.next_higher(previous), (
                    f"visar {rules.name(shown)} över {rules.name(previous)}: valde "
                    f"{rules.name(d.claim)}, förväntade {rules.name(rules.next_higher(previous))}"
                )


# -- Bägaren tillbaka efter ett helt varv (beslut 4b) -----------------------
def test_formeln_vet_inte_vad_spelaren_vet(base):
    """Kunskapen om det egna påståendet bor i taktikreglerna, inte i formeln.

    Utan regler räknar formeln med tärningarnas bild, hur säker spelaren än är.
    Att syna sitt eget falska påstående är alltså en karaktär, inte ett tal.
    """
    for kunskap in (True, False):
        beslut = base.decide_lap_end(52, lives=3, knows_false=kunskap)
        assert beslut.action == "slå", beslut


def test_regeln_ger_synen_nar_spelaren_vet_att_paståendet_ar_falskt():
    """Samma policy, men med taktikens regel: då synar den."""
    from meier.agents.roster import ROSTER

    policy = BasePolicy(
        AgentParams(), taktikregler=ROSTER["axel"].taktik.taktikregler
    )
    beslut = policy.decide_lap_end(52, lives=3, knows_false=True)
    assert beslut.action == "syna", beslut
    assert "påståendet är falskt" in beslut.reason


def test_vet_spelaren_att_paståendet_ar_sant_synar_den_inte(base):
    """En syn på ett sant påstående kostar spelaren livet, och det vet den."""
    beslut = base.decide_lap_end(52, lives=3, knows_false=False)
    assert beslut.action == "slå", beslut
    assert "sant" in beslut.reason


def test_utan_kunskap_avgor_tarningarnas_bild(base):
    """Lades påståendet utan att titta finns ingen kunskap, bara en sannolikhet.

    Ett lågt påstående är oftast sant, så synen lönar sig inte. Ett högt är
    oftare falskt, och då är synen värd att ta.
    """
    låg = base.decide_lap_end(31, lives=3, knows_false=None)
    hög = base.decide_lap_end(66, lives=3, knows_false=None)
    assert låg.action == "slå", låg
    assert hög.action == "syna", hög


def test_regeln_slar_aven_for_den_som_nastan_inte_bryr_sig(base):
    """Regeln är en karaktär: den gäller även när kalkylen inte skulle bära den."""
    from meier.agents.roster import ROSTER

    policy = BasePolicy(
        AgentParams(),
        tal=replace(base.tal, annans_liv_vikt=0.01),
        taktikregler=ROSTER["axel"].taktik.taktikregler,
    )
    assert policy.decide_lap_end(52, lives=3, knows_false=True).action == "syna"


# -- Platsen: den som sitter sist före den som vet --------------------------
def test_sista_platsen_synar_ett_falskt_pastende_alltid(framatblick):
    """Sitter den som satte påståendet kvar och har tittat finns ingen pass att gömma sig i.

    Ett falskt påstående testas då alltid, och ett sant aldrig av den spelaren:
    den höjer i stället. Det är hela skillnaden mot bordets medelvärde.
    """
    p_falskt, p_sant = framatblick._p_testad(52, svar_kvar=1, tittade=True)
    assert p_falskt == 1.0
    assert p_sant == 0.0


def test_bara_nasta_spelare_kan_falla(framatblick):
    """Efter ett pass ligger ansvaret hos nästa spelare, inte hos hela bordet.

    Skickar jag vidare är det nästa spelare som betalar om någon synar, alltså
    är det bara hen som kan fälla mig. Antalet som sitter efter henne ändrar
    därför ingenting — utom när hon är den som satte påståendet och har tittat.
    """
    p = framatblick._p_called(52)
    assert framatblick._p_testad(52, svar_kvar=3, tittade=True) == (p, p)
    assert framatblick._p_testad(52, svar_kvar=6, tittade=False) == (p, p)


def test_utan_plats_galler_bordets_synchans_for_bada_grenarna(base):
    """Utan uppgift om platsen värderas passen som förut."""
    p = base._p_called(52)
    assert base._p_testad(52) == (p, p)


def test_den_som_inte_tittade_ar_som_alla_andra(base):
    """Tittade hen inte kan hen syna ett sant påstående lika gärna som ett falskt."""
    p_falskt, p_sant = base._p_testad(52, svar_kvar=2, tittade=False)
    assert p_falskt == p_sant


def test_sista_platsen_gor_passen_dyrare(framatblick):
    """En pass till den som vet är ett vad, inte en gratis väg ut."""
    utan = framatblick._hold_value(61, 0.5)
    med = framatblick._hold_value(61, 0.5, svar_kvar=1, tittade=True)
    assert med < utan


def test_platsen_kan_valta_ett_beslut(framatblick):
    """Påstående 61 skickas vidare i dag; sist i varvet är det inte värt det.

    Marginalen är avstängd, för utan den avgör slumpen: gapet mellan "skicka"
    och "slå" vid 61 är mindre än marginalen. Den robusta delen — att platsen sänker
    passets värde med en halv liv — prövas i test_sista_platsen_gor_passen_dyrare.
    """
    pol = BasePolicy(AgentParams(unpredictability=0.0, förutseende=1.0))
    assert pol.decide_response(61).action == "skicka"
    sista = pol.decide_response(61, svar_kvar=1, tittade=True)
    assert sista.action != "skicka", sista


def test_forspranget_ar_hela_talet_vid_noll_forsiktighet():
    """Försprånget är talet gånger (1 - försiktighet), inte en tröskel mot syn."""
    tal = replace(Tal(), synförsprång=0.30)
    for försiktighet, väntat in ((0.0, 0.30), (0.5, 0.15), (1.0, 0.0)):
        pol = BasePolicy(AgentParams(caution=försiktighet), tal=tal)
        assert pol.inertia() == pytest.approx(väntat)


def test_forsiktighet_sanker_forspranget_alltsa_farre_synar():
    """Högre försiktighet ger mindre försprång, och då krävs mer av synen."""
    tal = replace(Tal(), synförsprång=0.30)
    modig = BasePolicy(AgentParams(caution=0.0, unpredictability=0.0), tal=tal)
    försiktig = BasePolicy(AgentParams(caution=1.0, unpredictability=0.0), tal=tal)
    assert modig.inertia() > försiktig.inertia()
    synar = sum(modig.decide_call(claim).action == "syna" for claim in rules.RANKING)
    försiktiga_synar = sum(
        försiktig.decide_call(claim).action == "syna" for claim in rules.RANKING
    )
    assert synar > försiktiga_synar


def test_platsen_ar_noll_vid_varvslutet(base):
    """Vid varvslutet finns ingen plats: då är det spelarens eget påstående."""
    situation = base._situation(31, 3, 0.5, jag_sade=True, vet_sant=True)
    assert situation["svar kvar i varvet"] == 0.0
    assert situation["den som satte påståendet tittade"] == 0.0


def test_utan_forutseende_ar_platsen_osynlig():
    """Förutseende 0: spelaren tänker inte på vem som får bägaren.

    Då gäller bordets synchans för båda grenarna, alltså värderingen som fanns
    innan platsen byggdes. Det är standardtaktikens läge.
    """
    utan_plats = BasePolicy(AgentParams(unpredictability=0.0))._hold_value(61, 0.5)
    blind = BasePolicy(AgentParams(unpredictability=0.0))
    med_plats = blind._hold_value(61, 0.5, svar_kvar=1, tittade=True)
    assert med_plats == pytest.approx(utan_plats)
    assert blind.decide_response(61, svar_kvar=1, tittade=True).action == "skicka"


def test_forutseende_halvvags_ligger_mittemellan():
    """Förutseende 0,5: varningen hörs till hälften."""
    utan_plats = BasePolicy(AgentParams(unpredictability=0.0))._hold_value(61, 0.5)
    full = BasePolicy(
        AgentParams(unpredictability=0.0, förutseende=1.0)
    )._hold_value(61, 0.5, svar_kvar=1, tittade=True)
    halv = BasePolicy(
        AgentParams(unpredictability=0.0, förutseende=0.5)
    )._hold_value(61, 0.5, svar_kvar=1, tittade=True)
    assert halv == pytest.approx((utan_plats + full) / 2)


def test_alla_profiler_tanker_inte_pa_platsen():
    """Alla profiler står på 0, så formeln räknar bara bordets synchans."""
    for nyckel, profil in ROSTER.items():
        assert profil.params.förutseende == 0.0, nyckel


# -- Slumpmarginalen: ett tal per svar ----------------------------------------


class _SkriptadSlump:
    """En rng som ger bestämda tal i tur och ordning, så testet vet vem som fick vad."""

    def __init__(self, *tal: float) -> None:
        self.tal = list(tal)
        self.antal = 0

    def uniform(self, a: float, b: float) -> float:
        self.antal += 1
        return self.tal.pop(0)


def _med_slump(*tal: float) -> BasePolicy:
    """Standardtaktiken med oförutsägbarhet 1 och en rng som ger ``tal`` i tur."""
    from meier.taktik import TAKTIKER, ladda_taktik

    taktik = ladda_taktik(TAKTIKER / "default.yaml")
    pol = BasePolicy(
        AgentParams(caution=0.5, unpredictability=1.0),
        tal=taktik.tal,
        taktikregler=taktik.taktikregler,
    )
    pol.rng = _SkriptadSlump(*tal)
    return pol


def test_varje_svar_drar_sitt_eget_slumptal():
    """Tre svar, tre dragningar — inte ett tal som delas av alla."""
    pol = _med_slump(1.0, -1.0, 0.0)
    beslut = pol.decide_response(63)
    assert pol.rng.antal == 3

    svaj = pol.tal.svaj_i_spelvärde * pol.params.unpredictability
    delta = {o["action"]: o["value"] - o["base"] for o in beslut.options}
    assert delta["syna"] == pytest.approx(svaj)
    assert delta["skicka"] == pytest.approx(-svaj)
    assert delta["slå"] == pytest.approx(0.0)


def test_marginalen_kan_avgora_mellan_syna_och_sla():
    """På 63 skiljer 0,13 liv mellan syna och slå, och marginalen är som mest 0,15.

    Med ett gemensamt tal för alla svar står skillnaden still, och då kan marginalen
    aldrig avgöra just den jämförelsen. Med ett tal per svar kan slå lyftas förbi.
    """
    assert _med_slump(0.0, 0.0, 0.0).decide_response(63).action == "syna"
    assert _med_slump(0.0, 0.0, 1.0).decide_response(63).action == "slå"


def test_utan_oforutsagbarhet_ar_svaret_detsamma_varje_gang():
    """Noll oförutsägbarhet ska ge samma svar i varje dragning, utan rng alls."""
    from meier.taktik import TAKTIKER, ladda_taktik

    taktik = ladda_taktik(TAKTIKER / "default.yaml")
    pol = BasePolicy(
        AgentParams(caution=0.5, unpredictability=0.0),
        tal=taktik.tal,
        taktikregler=taktik.taktikregler,
    )
    for claim in rules.RANKING:
        svar = {pol.decide_response(claim).action for _ in range(5)}
        assert len(svar) == 1

def test_slaget_varderas_utan_att_hela_bordet_raknas_in():
    """Den som slår bär påståendet, men bara nästa spelare kan syna det.

    Antalet som sitter efter får därför inte sänka slagets värde. Det var det
    som gjorde att skicka och slå såg farligare ut än de är.
    """

    def slåväg(p, **kw):
        beslut = p.decide_response(62, **kw)
        return next(o["base"] for o in beslut.options if o["action"] == "slå")

    blind = BasePolicy(AgentParams(förutseende=0.0, unpredictability=0.0))
    assert slåväg(blind, svar_kvar=6) == slåväg(blind), (
        "bordets storlek ska inte göra slaget mindre värt"
    )
    assert slåväg(blind, svar_kvar=1, tittade=True) == slåväg(blind, svar_kvar=1), (
        "utan förutseende ska titten inte flytta värdet"
    )

    # Vad nästa spelare vet hör till förutseendet, och gäller bara när hen är
    # den som satte påståendet.
    vaket = BasePolicy(AgentParams(förutseende=1.0, unpredictability=0.0))
    q = vaket.belief(63)
    tittat = vaket._hold_value(63, q, svar_kvar=1, tittade=True)
    otittat = vaket._hold_value(63, q, svar_kvar=1, tittade=False)
    assert tittat < otittat, (
        "en spelare som hör varningen värderar bärandet lägre när nästa spelare tittat"
    )
    # Ett slag sker utan titt, så det egna påståendet värderas alltid som otittat.
    assert slåväg(vaket, svar_kvar=1, tittade=True) == slåväg(vaket, svar_kvar=1)
    assert slåväg(vaket, svar_kvar=3, tittade=True) == slåväg(vaket, svar_kvar=3)


# -- Synrisken: nästa spelares benägenhet att syna -------------------------
def test_synrisken_foljer_tarningarna_vid_justering_noll():
    """Utan justering är risken hur ofta påståendet är falskt enligt tärningarna."""
    p = BasePolicy(AgentParams(), tal=replace(Tal(), synrisk_justering=0.0))
    for claim in (32, 41, 53, 65, 11, 22, 66, rules.MEIER):
        assert p._p_called(claim) == pytest.approx(CALL_ODDS[claim].p_win)
    assert p._p_called(31) == 0.0, "31 kan tärningarna aldrig visa mindre än"


def test_justeringen_skalar_risken():
    """Noll som tärningarna, minus ett aldrig, och över noll mot ett men inte förbi."""
    f = CALL_ODDS[53].p_win
    aldrig = BasePolicy(AgentParams(), tal=replace(Tal(), synrisk_justering=-1.0))
    halv = BasePolicy(AgentParams(), tal=replace(Tal(), synrisk_justering=-0.5))
    ingen = BasePolicy(AgentParams(), tal=replace(Tal(), synrisk_justering=0.0))
    mera = BasePolicy(AgentParams(), tal=replace(Tal(), synrisk_justering=1.0))

    assert aldrig._p_called(53) == 0.0
    assert halv._p_called(53) == pytest.approx(f * 0.5)
    assert ingen._p_called(53) == pytest.approx(f)
    assert mera._p_called(53) == pytest.approx(f * (2.0 - f))
    assert mera._p_called(53) < 1.0, "risken kan aldrig bli säker"


def test_justeringen_gor_lite_pa_hoga_pastenden():
    """Ett påstående som nästan alltid är falskt synas hur som helst."""
    f_låg = CALL_ODDS[41].p_win
    f_meier = CALL_ODDS[rules.MEIER].p_win
    höjd = BasePolicy(AgentParams(), tal=replace(Tal(), synrisk_justering=0.5))

    assert höjd._p_called(41) / f_låg > höjd._p_called(rules.MEIER) / f_meier, (
        "samma justering lyfter ett lågt påstående mer än Meier"
    )
