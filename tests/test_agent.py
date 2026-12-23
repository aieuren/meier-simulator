"""Tester för Meier-spelaragenten med en fejkad LLM.

Vi testar agentens logik (tolkning av LLM-svar, regelkoercion) utan att
anropa en riktig modell.
"""

import json

import pytest

from meier import rules
from meier.agents.base import Role
from meier.agents.player import MeierPlayerAgent
from meier.agents.roster import ROSTER, get_profile
from meier.llm import LLMClient


class FakeLLM(LLMClient):
    """LLM som returnerar ett förutbestämt svar."""

    def __init__(self, payload):
        self.payload = payload
        self.last_system = None
        self.last_user = None

    def complete(self, system, user, *, json_mode=False):
        self.last_system = system
        self.last_user = user
        return json.dumps(self.payload) if not isinstance(self.payload, str) else self.payload


def _role(key="kalkyl"):
    return Role(key=key, name=key, description="test", style="spela")


def make_agent(payload, role="kalkyl"):
    return MeierPlayerAgent(role=_role(role), llm=FakeLLM(payload))


def test_announce_parses_valid_claim():
    agent = make_agent({"claim": 52, "reasoning": "lagom"})
    ann = agent.announce((2, 5))
    assert ann.shown == 52
    assert ann.claim == 52
    assert ann.truth is True
    assert ann.line == "Jag säger 52."


def test_announce_ignores_line_from_model():
    """Modellen ska bara ta fram påståendet, inte formulera repliken."""
    agent = make_agent({"claim": 52, "line": "MITT EGET PÅSTÅENDE", "reasoning": "lagom"})
    ann = agent.announce((2, 5))
    assert ann.line == "Jag säger 52."
    assert "MITT EGET PÅSTÅENDE" not in ann.line


def test_prompts_do_not_ask_for_line():
    """Promptarna ska inte be modellen skriva en replik."""
    agent = make_agent({})
    for context in (
        agent._announce_context((2, 5), 52, None, []),
        agent._unseen_announce_context(52, [54, 53]),
        agent._full_lap_choice_context(52, [54, 53]),
        agent._decide_context(52, [54, 53], 3),
    ):
        assert "\"line\"" not in context


def test_announce_detects_lie():
    agent = make_agent({"claim": 65, "line": "65!", "reasoning": "bluffar"})
    ann = agent.announce((2, 5))
    assert ann.shown == 52
    assert ann.claim == 65
    assert ann.truth is False


def test_lower_claim_under_the_dice_counts_as_true():
    """Ett påstående under tärningarna är sant, inte en bluff.

    Reglerna: visar tärningarna minst påståendet förlorar synaren. Att säga 31 när
    man har 52 är alltså sant, bara svagare. Koden krävde förut exakt likhet och
    märkte det som bluff, vilket blåste upp bluffstatistiken.
    """
    agent = make_agent({"claim": 31, "reasoning": "svag sanning"})
    ann = agent.announce((2, 5))
    assert ann.shown == 52
    assert ann.claim == 31
    assert ann.truth is True
    assert ann.to_dict()["bluff"] is False


def test_announce_falls_back_to_truth_on_invalid_claim():
    agent = make_agent({"claim": "trams", "line": "?", "reasoning": ""})
    ann = agent.announce((3, 4))
    assert ann.claim == ann.shown == 43


def test_announce_forces_higher_claim_when_required():
    # Modellen föreslår ett för lågt påstående trots att den måste höja.
    from meier import rules

    agent = make_agent({"claim": 41, "line": "41", "reasoning": ""})
    ann = agent.announce((2, 1), previous_claim=52)  # tärningarna visar 21 (Meier)
    assert rules.is_higher(ann.claim, 52)


def test_announce_accepts_string_claim():
    agent = make_agent({"claim": "63", "line": "", "reasoning": ""})
    ann = agent.announce((3, 6))
    assert ann.claim == 63


def test_system_prompt_contains_rules():
    agent = make_agent({"claim": 11})
    prompt = agent.system_prompt()
    assert "Meier" in prompt
    assert "21" in prompt
    assert agent.name in prompt


def test_decide_parses_actions():
    for raw, expected in [
        ("syna", "syna"),
        ("slå", "slå"),
        ("skicka", "skicka"),
        ("Syna!", "syna"),
    ]:
        agent = make_agent({"action": raw, "claim": 65, "line": "", "reasoning": ""})
        decision = agent.decide(52)
        assert decision.action == expected


def test_decide_raise_gets_higher_claim():
    agent = make_agent({"action": "slå", "claim": 65, "line": "höjer", "reasoning": ""})
    decision = agent.decide(52)
    assert decision.action == "slå"
    assert decision.claim == 65


def test_decide_raise_with_invalid_claim_picks_higher():
    agent = make_agent({"action": "slå", "claim": 11, "line": "", "reasoning": ""})
    decision = agent.decide(52)  # måste höja över 52
    from meier import rules

    assert decision.claim is not None
    assert rules.is_higher(decision.claim, 52)


def test_decide_unknown_action_defaults_to_skicka():
    agent = make_agent({"action": "???", "claim": None, "line": "", "reasoning": ""})
    decision = agent.decide(43)
    assert decision.action == "skicka"


def test_decide_cannot_raise_over_meier():
    # Påståendet är Meier (högst) – går inte att slå, agenten får skicka vidare.
    agent = make_agent({"action": "slå", "claim": 11, "line": "", "reasoning": ""})
    decision = agent.decide(21)
    assert decision.action == "skicka"
    assert decision.claim is None


def test_roster_has_the_ten_players_and_the_four_slump_players():
    assert set(ROSTER) == {
        "axel",
        "berit",
        "cecilia",
        "david",
        "elsa",
        "filip",
        "görel",
        "helge",
        "inga",
        "johan",
        "slump1",
        "slump2",
        "slump3",
        "slump4",
    }
    names = {p.name for p in ROSTER.values()}
    assert len(names) == len(ROSTER)


def test_axel_is_the_llm_free_base_model():
    axel = ROSTER["axel"]
    assert axel.uses_llm is False
    assert axel.params.opponent_profiling == 0.0
    # Axel och Berit delar taktik; bara beslutsmotorn skiljer dem.
    assert axel.params == ROSTER["berit"].params


def test_get_profile_unknown_raises():
    with pytest.raises(ValueError):
        get_profile("finns-inte")


def test_prompt_explains_that_pairs_beat_singles():
    """Modellen läste ordningen som talordning och trodde 66 låg strax under Meier.

    En platt lista räcker inte. Prompten måste säga att par slår singlar och
    hur många påståenden som ligger över 66.
    """
    from meier import rules

    prompt = make_agent({"claim": 11}).system_prompt()

    assert "Par slår singlar" in prompt
    assert "55 högre än 66" in prompt
    assert "44 högre än 65" in prompt

    # Sex påståenden ligger över 66, inte bara Meier.
    over_66 = [rules.name(v) for v in rules.higher_options(66)]
    assert over_66 == ["21 – Meier", "11", "22", "33", "44", "55"]
    assert "sex påståenden" in prompt.lower()

    # Och 31 är lägst, så det finns alltid något att höja till.
    assert rules.next_higher(31) is not None


def test_prompt_does_not_claim_low_claims_are_hard_to_raise_over():
    """Ett lågt påstående är lätt att slå över, inte svårt.

    31 ger 94 % chans till ett sant högre slag, 11 bara 6 %. Riktningen är
    lätt att vända fel i prosan, så den låses här.
    """
    from meier import rules

    prompt = make_agent({"claim": 11}).system_prompt()
    assert "svårare för nästa spelare att slå över" not in prompt

    rolls = [rules.read_dice(a, b) for a in range(1, 7) for b in range(1, 7)]
    low = sum(1 for r in rolls if rules.is_higher(r, 31))
    high = sum(1 for r in rolls if rules.is_higher(r, 11))
    assert low > high, "ett lågt påstående ska vara lättare att slå över"


class ScriptedSeen:
    """Svarar på slagets val: titta på tärningarna (seen) eller avstå."""

    def __init__(self, seen: bool):
        self.seen = seen

    def complete(self, system, user, *, json_mode=False):
        if "SLAG – TITTA ELLER INTE TITTA" in user:
            return '{"seen": %s, "reasoning": "test"}' % (
                "true" if self.seen else "false"
            )
        return '{"claim": 52, "reasoning": "test"}'


def test_decide_signature_cannot_take_dice():
    """Skyddar mot att någon lägger till tärningarna i anropet senare."""
    import inspect

    params = set(inspect.signature(MeierPlayerAgent.decide).parameters)
    # ``situation``, ``kliv``, ``svar_kvar`` och ``tittade`` är allt bordet ser:
    # hur påståendet restes, hur stort klivet var, hur många som kan svara innan
    # bägaren går tillbaka, och om bägaren lyftes. Tärningarna får aldrig dit: då
    # skulle den som svarar kunna läsa av sin egen bägare.
    assert params == {
        "self",
        "claim",
        "lives",
        "opponent",
        "situation",
        "kliv",
        "svar_kvar",
        "tittade",
    }, (
        f"decide har fått nya parametrar: {params}. Om tärningarna läggs till "
        "bryts regeln att skicka vidare sker utan att syna."
    )


def test_announce_accepts_a_lower_claim_than_the_dice():
    """Reglerna tillåter 'det sanna, ett högre eller ett lägre'.

    Motorn ska acceptera ett lägre påstående. Att policyn sedan aldrig väljer det är
    ett strategival – se docs/regler/granskning.md.
    """
    from meier.agents.base import Role
    from meier.agents.player import MeierPlayerAgent

    class LowerLLM:
        def complete(self, system, user, json_mode=False):
            return '{"claim": 31, "line": "31", "reasoning": "lägre"}'

    role = Role(key="test", name="Test", description="t", style="t")
    agent = MeierPlayerAgent(role, llm=LowerLLM())
    announcement = agent.announce((5, 2))  # tärningarna visar 52
    assert announcement.claim == 31
    assert rules.compare(announcement.claim, 52) < 0


def test_shake_offers_the_player_a_look():
    """Reglerna låter spelaren lyfta på locket på sitt eget slag.

    Att titta är det normala, och att avstå är ett eget val. Frågan ska därför
    ställas, och prompten ska säga att titten är tillåten.
    """
    role = Role(key="test", name="Test", description="t", style="t")
    agent = MeierPlayerAgent(role, llm=ScriptedSeen(True))

    announcement = agent.announce_shake((5, 2), previous_claim=44)

    assert announcement.unseen is False, "spelaren valde att titta"
    assert announcement.choice_line == "Jag tittar på tärningarna."
    # Tärningarna 52 får styra påståendet, eftersom spelaren såg dem.
    assert announcement.shown == 52
    assert rules.compare(announcement.claim, 44) > 0, "påståendet måste vara högre än det förra"


def test_shake_can_choose_not_to_look():
    """Utan att titta är ett val, inte ett tvång. Det ska fortfarande gå."""
    role = Role(key="test", name="Test", description="t", style="t")
    agent = MeierPlayerAgent(role, llm=ScriptedSeen(False))

    announcement = agent.announce_shake((5, 2), previous_claim=44)

    assert announcement.unseen is True
    assert announcement.choice_line == "Jag påstår utan att titta."
    assert rules.compare(announcement.claim, 44) > 0


def test_shake_prompt_says_the_look_is_allowed():
    """Prompten får aldrig påstå att locket måste ligga kvar vid ett slag."""
    role = Role(key="test", name="Test", description="t", style="t")
    agent = MeierPlayerAgent(role, llm=ScriptedSeen(True))
    prompt = agent._shake_choice_context(44)

    assert "får lyfta på det" in prompt
    assert "Titta: du ser tärningarna" in prompt
    assert "får inte" not in prompt.lower(), "prompten får inte förbjuda titten"
