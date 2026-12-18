"""Bedömningen av klivet: den som svarar får veta hur stort höjningen var.

Alla påståenden är offentliga, så klivet är det också. Testerna låser att klivet
når spelaren, att det räknas rätt ur det förra påståendet, och att kurvan bara
rör tron när vikten är satt. Vikten 0 ska ge exakt dagens spel.
"""

import pytest

from meier import rules
from meier.policy import CALL_ODDS, AgentParams, BasePolicy
from meier.taktik import Tal, TaktikFel

#: En kurva som säger att ett kliv oftast är en bluff och ett stort hopp sällan.
KURVA = dict(kliv_ett=0.9, kliv_mellan=0.2, kliv_stort=0.05)


def _policy(vikt: float, **kurva) -> BasePolicy:
    return BasePolicy(params=AgentParams(), tal=Tal(klivvikt=vikt, **kurva))


def test_klivet_rör_inte_tron_när_vikten_är_noll():
    """Standardvärdet ska ge exakt dagens spel, oavsett vad kurvan säger."""
    policy = _policy(0.0, **KURVA)
    for claim in rules.RANKING:
        utan = policy.belief(claim)
        for kliv in (1, 2, 4, 9):
            assert policy.belief(claim, kliv=kliv) == utan


def test_ett_kliv_talar_för_bluff_och_ett_stort_för_sanning():
    policy = _policy(1.0, **KURVA)
    claim = 62
    assert policy.belief(claim, kliv=1) > policy.belief(claim, kliv=4)
    assert policy.belief(claim, kliv=1) == pytest.approx(KURVA["kliv_ett"])
    assert policy.belief(claim, kliv=4) == pytest.approx(KURVA["kliv_stort"])


def test_kurvan_har_tre_klasser():
    tal = Tal(**KURVA)
    assert tal.klivkurva(1) == KURVA["kliv_ett"]
    assert tal.klivkurva(2) == KURVA["kliv_mellan"]
    assert tal.klivkurva(3) == KURVA["kliv_mellan"]
    assert tal.klivkurva(4) == KURVA["kliv_stort"]
    assert tal.klivkurva(18) == KURVA["kliv_stort"]


def test_vikten_blandar_kurvan_med_tärningarna():
    """Halv vikt ska ge mittpunkten mellan kurvan och tärningarnas bild."""
    claim = 62
    tärningar = CALL_ODDS[claim].p_win
    policy = _policy(0.5, **KURVA)
    väntat = 0.5 * KURVA["kliv_ett"] + 0.5 * tärningar
    assert policy.belief(claim, kliv=1) == pytest.approx(väntat)


def test_klivvikt_utan_kurva_är_ett_fel():
    """Utan kurva blir varje påstående säkert sant, och då synar ingen."""
    with pytest.raises(TaktikFel, match="klivvikt kräver en kurva"):
        Tal(klivvikt=0.5)


def test_klivet_räknas_ur_det_förra_påståendet():
    from meier.agents.roster import make_rule_player
    from meier.session import Session

    session = Session.new([make_rule_player("axel"), make_rule_player("berit")])
    # 65 står, och det höjdes över 62: klivet är tre steg (63, 64, 65).
    session.previous_claim = 62
    assert session.kliv_of(65) == 3
    assert session.kliv_of(65) == rules.rank(62) - rules.rank(65)

    # Ett kliv är alltid minst ett steg: 63 är minsta höjningen över 62.
    assert session.kliv_of(63) == 1

    # En öppning har ingen föregångare, alltså inget kliv att bedöma.
    session.previous_claim = None
    assert session.kliv_of(62) is None
