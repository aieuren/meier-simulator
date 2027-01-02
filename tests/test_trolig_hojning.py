"""Trolig höjning: höjningens storlek ska inte avslöja handen.

Regeln: den som måste bluffa säger annars alltid minsta klivet, och den som
säger sanningen hoppar till sina tärningar. Skillnaden är hela läckan.

Taktikfilen väljer väg med ``sätt_att_bluffa``. ``minsta`` tar den billigaste lögnen,
``trolig`` drar ur tärningarnas egen fördelning — alltså samma fördelning som
en ärlig höjning har — och då går de två inte att skilja på storleken, vid
vilken oförutsägbarhet som helst. Profilen styr inte detta.

Testerna låser fyra saker: att ``minsta`` ger den billigaste lögnen exakt, att
påståendet alltid är lagligt, att ``trolig`` gör bluff och ärlig höjning
identiska, och att slaget utan titt följer samma flagga.
"""

import random
from collections import Counter

from meier import rules
from meier.policy import OUTCOME_P, AgentParams, BasePolicy

FÖRRA = 62


def _policy(u: float = 0.0, frö: int = 0, sätt_att_bluffa: str = "minsta") -> BasePolicy:
    return BasePolicy(
        params=AgentParams(oförutsägbarhet=u),
        rng=random.Random(frö),
        sätt_att_bluffa=sätt_att_bluffa,
    )


def _lagliga(förra: int | None) -> list[int]:
    return list(rules.RANKING) if förra is None else rules.higher_options(förra)


def _fördela(policy: BasePolicy, händer: list[int], n: int, frö: int = 99) -> dict[int, float]:
    """Andelen påståenden per värde, när handen dras ur ``händer``."""
    rng = random.Random(frö)
    vikter = [OUTCOME_P[v] for v in händer]
    korg: Counter[int] = Counter()
    for _ in range(n):
        hand = rng.choices(händer, weights=vikter, k=1)[0]
        korg[policy.decide_claim(hand, previous_claim=FÖRRA).claim] += 1
    return {v: korg[v] / n for v in korg}


def test_utan_flagga_ar_höjningen_som_den_var():
    """``minsta`` är standard: sanningen, eller minsta klivet när regeln tvingar."""
    policy = _policy()
    for förra in (None, *rules.RANKING):
        lagliga = _lagliga(förra)
        if not lagliga:
            continue
        for shown in rules.RANKING:
            väntat = shown if shown in lagliga else lagliga[-1]
            assert policy.decide_claim(shown, previous_claim=förra).claim == väntat, (
                f"visade {rules.name(shown)} över {förra}: väntade {rules.name(väntat)}"
            )


def test_paståendet_är_alltid_lagligt():
    for sätt_att_bluffa in ("minsta", "trolig"):
        policy = _policy(u=1.0, frö=7, sätt_att_bluffa=sätt_att_bluffa)
        for förra in (None, *rules.RANKING):
            lagliga = _lagliga(förra)
            if not lagliga:
                continue
            for shown in rules.RANKING:
                for _ in range(20):
                    claim = policy.decide_claim(shown, previous_claim=förra).claim
                    assert claim in lagliga, (
                        f"{sätt_att_bluffa}: {rules.name(claim)} är inte lagligt över "
                        f"{rules.name(förra) if förra else 'öppningen'}"
                    )


def test_oforutsagbarheten_rör_inte_paståendet():
    """Flaggan, inte profilen, avgör hur bluffen läggs.

    Vid full oförutsägbarhet ska ``minsta`` fortfarande ge exakt den billigaste
    lögnen. Tidigare drog oförutsägbarheten hälften av bluffarna till ett
    tärningslikt tal, oavsett om någon kunde bedöma klivet.
    """
    policy = _policy(u=1.0, frö=3, sätt_att_bluffa="minsta")
    minsta = rules.higher_options(FÖRRA)[-1]
    for _ in range(200):
        assert policy.decide_claim(41, previous_claim=FÖRRA).claim == minsta
    assert policy.decide_claim(rules.MEIER, previous_claim=FÖRRA).claim == rules.MEIER


def test_tärningslikt_kliv_går_inte_att_skilja_från_sanningen():
    """Med ``trolig`` ska en bluff och en ärlig höjning ge samma fördelning.

    Ingen andel, ingen oförutsägbarhet: fördelningen är tärningarnas egen, och
    därför identisk med den en ärlig höjning har. Meier ingår som alla andra
    kast, så just Meier är inget tecken heller.
    """
    policy = _policy(u=0.0, frö=11, sätt_att_bluffa="trolig")
    lagliga = rules.higher_options(FÖRRA)
    ärliga = [v for v in rules.RANKING if v in lagliga]
    bluffar = [v for v in rules.RANKING if v not in lagliga]

    a = _fördela(policy, ärliga, 6000)
    b = _fördela(policy, bluffar, 6000)
    for claim in lagliga:
        skillnad = abs(a.get(claim, 0.0) - b.get(claim, 0.0))
        assert skillnad < 0.03, (
            f"{rules.name(claim)}: ärlig {a.get(claim, 0.0):.3f}, "
            f"bluff {b.get(claim, 0.0):.3f}"
        )


def test_den_som_bluffar_kan_säga_högre_än_minsta_klivet():
    """En bluff ska kunna ligga högre än minsta klivet, som en ärlig höjning."""
    policy = _policy(frö=5, sätt_att_bluffa="trolig")
    minsta = rules.higher_options(FÖRRA)[-1]
    n = 2000
    # 41 är under 62, alltså måste spelaren bluffa.
    troliga = sum(
        policy.decide_claim(41, previous_claim=FÖRRA).claim != minsta for _ in range(n)
    )
    assert troliga / n > 0.8, f"{troliga / n:.2f} av gångerna"


def test_slaget_utan_titt_följer_samma_flagga():
    """Slaget utan titt ska lägga påståendet på samma sätt som en bluff.

    Spelaren har inte tittat, så påståendet är en gissning. Med ``trolig`` ska
    den gissningen se ut som en ärlig höjning, alltså som om hen hade tittat.
    """
    minsta = rules.higher_options(FÖRRA)[-1]

    försiktig = _policy(frö=5)
    for _ in range(50):
        assert försiktig.decide_raise(FÖRRA).claim == minsta

    gissande = _policy(frö=5, sätt_att_bluffa="trolig")
    slag = Counter(gissande.decide_raise(FÖRRA).claim for _ in range(6000))
    lagliga = rules.higher_options(FÖRRA)
    rng = random.Random(7)
    vikter = [OUTCOME_P[v] for v in lagliga]
    ärlig: Counter[int] = Counter()
    for _ in range(6000):
        ärlig[rng.choices(lagliga, weights=vikter, k=1)[0]] += 1
    for claim in lagliga:
        skillnad = abs(slag[claim] / 6000 - ärlig[claim] / 6000)
        assert skillnad < 0.03, f"{rules.name(claim)}: slag {slag[claim]}, ärlig {ärlig[claim]}"
