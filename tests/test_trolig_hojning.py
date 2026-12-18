"""Trolig höjning: höjningens storlek ska inte avslöja handen.

Regeln: den som måste bluffa säger annars alltid minsta klivet, och den som
säger sanningen hoppar till sina tärningar. Skillnaden är hela läckan.
Oförutsägbarheten drar båda mot samma mitt, och vid 1 går de två
fördelningarna inte att skilja.

Testerna låser tre saker: att 0 ger det gamla beteendet exakt, att påståendet
alltid är lagligt, och att läckan faktiskt minskar när oförutsägbarheten stiger.
"""

import random
from collections import Counter

from meier import rules
from meier.policy import OUTCOME_P, AgentParams, BasePolicy

FÖRRA = 62


def _policy(u: float, frö: int = 0) -> BasePolicy:
    return BasePolicy(params=AgentParams(unpredictability=u), rng=random.Random(frö))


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


def test_utan_oforutsagbarhet_ar_höjningen_som_den_var():
    """Vid 0 gäller det gamla: sanningen, eller minsta klivet när regeln tvingar."""
    policy = _policy(0.0)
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
    for u in (0.0, 0.3, 1.0):
        policy = _policy(u, frö=7)
        for förra in (None, *rules.RANKING):
            lagliga = _lagliga(förra)
            if not lagliga:
                continue
            for shown in rules.RANKING:
                for _ in range(20):
                    claim = policy.decide_claim(shown, previous_claim=förra).claim
                    assert claim in lagliga, (
                        f"u={u}: {rules.name(claim)} är inte lagligt över "
                        f"{rules.name(förra) if förra else 'öppningen'}"
                    )


def test_meier_är_inget_undantag():
    """Den som har Meier döljer det som alla andra, och betalar själv för det.

    Vid 0 sägs Meier alltid. Vid 1 sägs det hälften så ofta: resten av gångerna
    tar spelaren minsta klivet, vilket är sant och därför inte kostar ett liv.
    Priset är den vinst hen hade gjort om påståendet blivit synat.
    """
    förra = 62
    minsta = rules.higher_options(förra)[-1]

    förutsägbar = _policy(0.0, frö=3)
    assert förutsägbar.decide_claim(rules.MEIER, previous_claim=förra).claim == rules.MEIER

    oförutsägbar = _policy(1.0, frö=3)
    n = 2000
    meier = sum(
        oförutsägbar.decide_claim(rules.MEIER, previous_claim=förra).claim == rules.MEIER
        for _ in range(n)
    )
    assert 0.4 < meier / n < 0.6, f"{meier / n:.2f} av gångerna"
    assert oförutsägbar.decide_claim(rules.MEIER, previous_claim=förra).claim in {
        rules.MEIER,
        minsta,
    }


def test_den_ärliga_säger_ibland_mindre_än_hen_har():
    """Med 65 över 62 säger en fullt oförutsägbar spelare 63 ungefär varannan gång."""
    policy = _policy(1.0, frö=5)
    minsta = rules.higher_options(FÖRRA)[-1]
    n = 2000
    små = sum(
        policy.decide_claim(65, previous_claim=FÖRRA).claim == minsta for _ in range(n)
    )
    assert 0.4 < små / n < 0.6, f"{små / n:.2f} av gångerna"


def test_den_som_bluffar_säger_en_trolig_höjning():
    """En bluff ska kunna ligga högre än minsta klivet, som en ärlig höjning."""
    policy = _policy(1.0, frö=5)
    lagliga = rules.higher_options(FÖRRA)
    minsta = lagliga[-1]
    n = 2000
    # 41 är under 62, alltså måste spelaren bluffa.
    troliga = sum(
        policy.decide_claim(41, previous_claim=FÖRRA).claim != minsta for _ in range(n)
    )
    assert 0.4 < troliga / n < 0.6, f"{troliga / n:.2f} av gångerna"


def test_vid_full_oforutsagbarhet_avslöjar_inte_storleken_handen():
    """Vid 1 ska en bluff och en ärlig höjning ge samma fördelning av påståenden.

    Meier ingår som alla andra kast: den som har Meier döljer det hälften av
    gångerna. Annars vore just Meier ett tecken, och bordet kunde läsa handen på
    det kast som är mest värt att dölja.
    """
    policy = _policy(1.0, frö=11)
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


def test_lackan_minskar_med_oforutsagbarheten():
    """Skillnaden mellan de två fördelningarna ska falla mot noll."""
    lagliga = rules.higher_options(FÖRRA)
    ärliga = [v for v in rules.RANKING if v in lagliga]
    bluffar = [v for v in rules.RANKING if v not in lagliga]

    def läcka(u: float) -> float:
        policy = _policy(u, frö=int(u * 100))
        a = _fördela(policy, ärliga, 4000)
        b = _fördela(policy, bluffar, 4000)
        return max(abs(a.get(c, 0.0) - b.get(c, 0.0)) for c in lagliga)

    öppen, halv, stängd = läcka(0.0), läcka(0.5), läcka(1.0)
    assert öppen > halv > stängd, f"{öppen:.2f} > {halv:.2f} > {stängd:.2f}"
    assert öppen > 0.6, "vid 0 ska handen synas tydligt"
    assert stängd < 0.02, "vid 1 ska handen inte synas alls"
