"""Bedömningen av höjningens storlek: den som svarar får veta hur stort klivet var.

Alla påståenden är offentliga, så klivet är det också. Testerna låser att klivet
når spelaren, att det räknas rätt ur det förra påståendet, att misstron bara kan
höja tron, och att talet 0 ger exakt dagens spel.
"""

import pytest

from meier import rules
from meier.policy import CALL_ODDS, AgentParams, BasePolicy
from meier.taktik import Tal


def _policy(misstro: float) -> BasePolicy:
    return BasePolicy(params=AgentParams(), tal=Tal(misstro_mot_små_höjningar=misstro))


def _kliv(previous: int, claim: int) -> int:
    return rules.rank(previous) - rules.rank(claim)


def _tro(previous: int, claim: int, misstro: float, tittade: bool = True) -> float:
    return _policy(misstro).belief(claim, kliv=_kliv(previous, claim), tittade=tittade)


def test_misstron_rör_inte_tron_när_talet_är_noll():
    """Standardvärdet ska ge exakt dagens spel, oavsett hur höjningen såg ut."""
    policy = _policy(0.0)
    for claim in rules.RANKING:
        utan = policy.belief(claim)
        for kliv in (1, 2, 4, 9):
            assert policy.belief(claim, kliv=kliv, tittade=True) == utan


def test_talet_noll_är_tärningarnas_odds():
    for claim in rules.RANKING:
        assert _policy(0.0).belief(claim) == CALL_ODDS[claim].p_win


def test_ett_litet_kliv_är_mer_misstänkt_än_ett_stort():
    assert _tro(61, 62, 0.5) > _policy(0.5).belief(62)
    assert _tro(61, 66, 0.5) == _policy(0.5).belief(66)


def test_misstron_kan_bara_höja_tron():
    for previous in rules.RANKING:
        for claim in rules.RANKING:
            if rules.rank(claim) >= rules.rank(previous):
                continue
            for misstro in (0.0, 0.25, 0.5, 1.0):
                assert _tro(previous, claim, misstro) >= CALL_ODDS[claim].p_win


@pytest.mark.parametrize(
    "previous, claim, förväntat",
    [
        # (förra påståendet, nya påståendet, tron vid misstro 0 / 0,5 / 1)
        (31, 32, (0.05, 0.22, 0.33)),
        (31, 66, (0.80, 0.80, 0.80)),
        (61, 62, (0.54, 0.78, 0.85)),
        (61, 66, (0.80, 0.80, 0.80)),
        (44, 33, (0.91, 0.92, 0.93)),
    ],
)
def test_kontrolltabellen(previous, claim, förväntat):
    """Tabellen i förslaget, rad för rad: kontrollen av formeln."""
    for misstro, tro in zip((0.0, 0.5, 1.0), förväntat):
        assert _tro(previous, claim, misstro) == pytest.approx(tro, abs=0.01)


def test_misstron_avtar_med_klivet_för_samma_påstående():
    """Samma mål, olika långt kliv: ju kortare höjning, desto mer misstänkt."""
    claim = 63
    tro = [_tro(previous, claim, 0.5) for previous in (62, 61, 54)]
    assert tro[0] > tro[1] > tro[2] >= CALL_ODDS[claim].p_win


def test_misstron_kräver_att_höjaren_har_tittat():
    """Utan titt vet den som höjer inte vad den kan säga, och då säger klivet inget."""
    policy = _policy(0.5)
    assert policy.belief(62, kliv=1, tittade=False) == CALL_ODDS[62].p_win
    assert policy.belief(62, kliv=1, tittade=True) > CALL_ODDS[62].p_win


def test_en_oppning_har_inget_kliv_att_bedöma():
    policy = _policy(1.0)
    assert policy.belief(62, kliv=None, tittade=True) == CALL_ODDS[62].p_win


def test_misstänksam_synar_den_lilla_höjningen_som_annars_skickas_vidare():
    from dataclasses import replace

    from meier.agents.roster import make_rule_player

    spelare = make_rule_player("cecilia")
    # Provet gäller klivet, inte marginalen: utan oförutsägbarhet avgör bara klivet.
    spelare.policy = replace(
        spelare.policy,
        params=replace(spelare.policy.params, oförutsägbarhet=0.0),
    )
    assert spelare.policy.decide_response(62, kliv=1, tittade=True).action == "syna"
    assert spelare.policy.decide_response(62, kliv=1, tittade=False).action == "skicka"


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
