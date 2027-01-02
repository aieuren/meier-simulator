"""Tester för den interaktiva sessionen (utan riktiga LLM-anrop)."""

import random

import pytest

from meier import match, rules
from meier.agents.base import Role
from meier.agents.player import ActionDecision, Announcement, MeierPlayerAgent
from meier.opponents import OpponentTracker
from meier.session import LogEntry, Session, describe_entry


class _FixedRoll(random.Random):
    """RNG som alltid slår ett bestämt tärningspar.

    ``Session.rng`` används både för att blanda ordningen och för att slå
    tärningarna. Den här ger samma par varje gång, så ett test som handlar om
    *att* tärningarna slås om inte faller på att de råkade bli lika.
    """

    def __init__(self, pair):
        super().__init__()
        self._pair = pair

    def choices(self, population, weights=None, *, cum_weights=None, k=1):
        return [self._pair[i % 2] for i in range(k)]


class ScriptedLLM:
    """LLM som svarar enligt ett manus beroende på sammanhanget.

    ``claims`` används i tur och ordning för påståenden (första påståendet och höjningar).
    ``actions`` används i tur och ordning för beslut mot ett påstående.
    """

    def __init__(self, claims=None, actions=None, unseen=False, seen=True):
        self.claims = list(claims or [])
        self.actions = list(actions or [])
        self.unseen = unseen
        self.seen = seen
        self._claim_i = 0
        self._act_i = 0

    def _next_claim(self, default):
        if self._claim_i < len(self.claims):
            v = self.claims[self._claim_i]
            self._claim_i += 1
            return v
        return default

    def complete(self, system, user, *, json_mode=False):
        # Fullt varv utan syn: spelaren väljer att titta eller påstå utan att titta.
        if "helt varv" in user and "TITTA ELLER INTE TITTA" in user:
            return (
                '{"unseen": %s, "line": "Jag höjer.", "reasoning": "test"}'
                % ("true" if self.unseen else "false")
            )

        # Slag: spelaren väljer först om den vill titta på sina egna tärningar.
        if "SLAG – TITTA ELLER INTE TITTA" in user:
            return (
                '{"seen": %s, "reasoning": "test"}'
                % ("true" if self.seen else "false")
            )

        # Påstående (efter titt) eller slag utan att titta.
        if "MÅSTE säga" in user or "utan att titta" in user:
            claim = self._next_claim(52)
            return '{"claim": %s, "line": "Jag höjer.", "reasoning": "test"}' % claim

        # Beslut mot ett påstående.
        if "DITT VAL" in user:
            if self._act_i < len(self.actions):
                act = self.actions[self._act_i]
                self._act_i += 1
            else:
                act = "syna"
            if act == "slå":
                claim = self._next_claim(66)
                return (
                    '{"action": "slå", "claim": %s, "line": "Jag slår!", "reasoning": "test"}'
                    % claim
                )
            return '{"action": "%s", "line": "Jag gör så.", "reasoning": "test"}' % act

        # Första påståendet (tittat i smyg).
        claim = self._next_claim(52)
        return '{"claim": %s, "line": "Jag säger så.", "reasoning": "test"}' % claim


def make_player(key, llm=None):
    role = Role(key=key, name=f"Spelare-{key}", description="test", style="spela")
    return MeierPlayerAgent(role=role, llm=llm or ScriptedLLM())


def test_session_requires_two_players():
    with pytest.raises(ValueError):
        Session.new([make_player("a")])


def test_session_shuffles_the_order():
    """Ordningen ska slumpas, och varje spelare ska vara med exakt en gång."""
    players = [make_player(k) for k in ("a", "b", "c", "d")]
    session = Session.new(players)
    assert sorted(session.order) == [0, 1, 2, 3]
    # Över många sessioner ska ordningen variera — annars är den inte slumpad.
    orders = {tuple(Session.new(players).order) for _ in range(40)}
    assert len(orders) > 1


def test_session_starts_with_pending_roll():
    players = [make_player(k) for k in ("a", "b")]
    session = Session.new(players)
    state = session.to_dict()
    assert state["phase"] == "awaiting_ok"
    assert state["step_kind"] == "roll"
    assert state["pending"]["kind"] == "roll"
    assert 11 <= state["pending"]["shown"] <= 66


def test_first_roll_produces_claim_then_awaits_action():
    players = [make_player(k, ScriptedLLM(claims=[44])) for k in ("a", "b")]
    session = Session.new(players)
    first = session.current_player.name
    entry = session.advance()

    assert entry.player_name == first
    assert entry.action == "påstå"
    assert entry.claim == 44

    state = session.to_dict()
    assert state["step_kind"] == "action"
    assert state["pending"]["kind"] == "action"
    assert state["pending"]["claim"] == 44
    assert state["pending"]["claimer"] == first


def test_session_dict_reports_order_and_starter():
    players = [make_player(k) for k in ("a", "b", "c", "d")]
    session = Session.new(players)
    state = session.to_dict()
    assert [p["name"] for p in state["order"]] == [
        players[i].name for i in session.order
    ]
    # Den som börjar är den första i ordningen.
    assert state["starter"] == players[session.order[0]].name


def test_skicka_logs_accepted_claim_and_keeps_same_claim():
    players = [
        make_player(k, ScriptedLLM(claims=[44], actions=["skicka"])) for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påstående 44
    entry = session.advance()  # skickar vidare

    assert entry.action == "skicka"
    # Påståendet spelaren svarar på, och det är oförändrat efter ett skickande.
    assert entry.accepted_claim == 44
    assert entry.claim == 44
    assert entry.to_dict()["accepted_claim_name"] == "44"


def test_skicka_marks_whether_the_carried_claim_is_true():
    """Den som skickar vidare säger inget eget bud, men bär budet.

    Flaggan ska spegla budet mot tärningarna. Förr sattes den till False rakt
    av, och då såg varje vidarebefordran ut som en bluff i loggen.
    """
    players = [
        make_player(k, ScriptedLLM(claims=[44], actions=["skicka"])) for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påstående 44, tärningarna läses av
    entry = session.advance()  # skickar vidare

    shown = rules.read_dice(*entry.dice)
    assert entry.truth is rules.is_true_claim(entry.claim, shown)


def test_slag_logs_accepted_claim_and_new_claim_separately():
    players = [
        make_player(k, ScriptedLLM(claims=[44], actions=["slå"])) for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påstående 44
    entry = session.advance()  # slår över 44 med ett nytt påstående

    assert entry.action == "slå"
    # Påståendet spelaren svarar på är 44; det nya (sagda) påståendet är högre.
    assert entry.accepted_claim == 44
    assert entry.claim != entry.accepted_claim
    assert rules.is_higher(entry.claim, entry.accepted_claim)


def test_syna_logs_accepted_claim():
    players = [
        make_player(k, ScriptedLLM(claims=[66], actions=["syna"])) for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påstående 66
    entry = session.advance()  # synar påståendet

    assert entry.action == "syna"
    assert entry.accepted_claim == 66
    assert entry.to_dict()["accepted_claim_name"] == "66"


def test_syna_keeps_the_callers_reasoning():
    # Synen är spelarens mest avgörande beslut – motiveringen måste bevaras.
    players = [
        make_player(k, ScriptedLLM(claims=[66], actions=["syna"])) for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påstående 66
    entry = session.advance()  # synar påståendet

    assert entry.action == "syna"
    assert entry.reasoning == "test"
    # Repliken byggs lokalt ur draget; modellens egen "line" används aldrig.
    assert entry.line == "Jag synar 66."
    # Samma motivering finns i synresultatet (som frontend visar).
    assert session.result is not None
    assert session.result.reasoning == "test"
    assert session.to_dict()["result"]["reasoning"] == "test"


def test_skicka_passes_claim_and_gives_the_claimer_the_choice():
    players = [
        make_player(k, ScriptedLLM(claims=[44], actions=["skicka"])) for k in ("a", "b")
    ]
    session = Session.new(players)
    order = session.order
    session.advance()  # första påståendet
    entry = session.advance()  # nästa spelare skickar vidare

    assert entry.action == "skicka"
    assert entry.claim == 44
    # Nästa aktör är den som satte påståendet (bara två spelare), och den får
    # inte skicka vidare: den ska välja mellan att syna och att höja.
    assert session.to_dict()["step_kind"] == "lap_end"
    assert session.current_player.name == players[order[0]].name


def test_full_loop_lets_the_claimer_raise():
    # 33 är högre än 44 i Meier-ordningen, så den som bär påståendet kan höja
    # till 33.
    players = [
        make_player(k, ScriptedLLM(claims=[44, 33], actions=["skicka"]))
        for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påstående 44
    session.advance()  # skicka -> fullt varv utan syn
    assert session.to_dict()["step_kind"] == "lap_end"

    # Den enkla agenten väljer alltid att höja. Då slås tärningarna om och
    # påståendet läggs i samma steg.
    entry = session.advance()
    assert entry.action == "höja"
    assert entry.claim == 33
    assert entry.previous_claim == 44
    assert rules.is_higher(33, 44)
    assert session.to_dict()["step_kind"] == "action"


def test_forced_raise_rerolls_the_dice():
    # När bägaren gått ett helt varv slås tärningarna om: en ny "roll"-rad
    # loggas och pending_dice uppdateras till det nya slaget.
    players = [
        make_player(k, ScriptedLLM(claims=[44, 33], actions=["skicka"]))
        for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påstående 44
    old_dice = session.pending_dice

    # Omslaget kan annars råka ge samma utfall som förra slaget (1 chans på 21),
    # och då faller testet av ett skäl som inte har med saken att göra. Styr
    # slaget till ett par som skiljer sig från det gamla.
    other = next(
        pair for pair in ((1, 1), (2, 2), (3, 3), (4, 4), (5, 5), (6, 6))
        if rules.read_dice(*pair) != rules.read_dice(*old_dice)
    )
    session.rng = _FixedRoll(other)

    session.advance()  # skicka -> fullt varv utan syn
    entry = session.advance()  # höjning: tärningarna slås om

    kinds = [row["kind"] for row in session.to_dict()["log"]]
    # roll, action(påstående), action(skicka), roll(omslag), action(höja)
    assert kinds == ["roll", "action", "action", "roll", "action"]
    assert entry.dice == session.pending_dice
    assert session.pending_dice != old_dice
    # En senare syn ska döma mot de omslagna tärningarna.
    assert session.to_dict()["pending"]["dice"] == list(entry.dice)


def test_forced_raise_can_be_unseen():
    # Den som bär påståendet får själv välja att påstå utan att titta på de
    # omslagna tärningarna.
    players = [
        make_player(k, ScriptedLLM(claims=[44, 33], actions=["skicka"], unseen=True))
        for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påstående 44
    session.advance()  # skicka -> fullt varv utan syn
    entry = session.advance()  # höjning, utan att titta

    assert entry.action == "höja"
    assert entry.unseen is True
    stats = match._player_stats(session.log, [p.name for p in players])
    # Höjningsbudet utan att titta räknas som "unseen", inte som bluff eller sanning.
    assert stats[entry.player_name]["unseen"] == 1
    assert stats[entry.player_name]["claims"] == 2
    assert stats[entry.player_name]["bluffs"] + stats[entry.player_name]["truths"] == 1


def test_forced_raise_keeps_the_look_or_unseen_reasoning():
    # Vid fullt varv utan syn väljer spelaren att titta eller påstå utan att titta.
    # Motiveringen för *det valet* ska bevaras på höjningsraden.
    players = [
        make_player(k, ScriptedLLM(claims=[44, 33], actions=["skicka"], unseen=True))
        for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påstående 44
    session.advance()  # skicka -> fullt varv utan syn
    entry = session.advance()  # höjning, utan att titta

    assert entry.action == "höja"
    assert entry.unseen is True
    assert entry.choice_reasoning == "test"
    # Repliken beskriver valet och byggs lokalt; motiveringen kommer från modellen.
    assert entry.choice_line == "Jag påstår utan att titta."
    assert entry.to_dict()["choice_reasoning"] == "test"


def test_slag_logs_fresh_roll_before_action():
    # Att slå är att skaka bägaren på nytt: ett färskt slag loggas före påståendet.
    players = [
        make_player(k, ScriptedLLM(claims=[44], actions=["slå"])) for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påstående 44
    entry = session.advance()  # nästa spelare slår
    kinds = [row["kind"] for row in session.to_dict()["log"]]
    assert kinds == ["roll", "action", "roll", "action"]
    assert entry.action == "slå"
    # Att titta är det normala vid ett slag: spelaren ser sina nya tärningar.
    assert entry.unseen is False
    assert entry.choice_line == "Jag tittar på tärningarna."


def test_slag_after_a_look_is_a_truth_or_bluff_claim():
    # Den som tittar på sitt eget slag gör ett medvetet påstående: det räknas
    # som sanning eller bluff, precis som ett vanligt påstående.
    players = [
        make_player(k, ScriptedLLM(claims=[44, 31], actions=["slå"])) for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påstående 44
    entry = session.advance()  # nästa spelare slår och tittar

    assert entry.action == "slå"
    assert entry.unseen is False
    # Spelaren såg tärningarna, så påståendet kan dömas direkt: antingen sant
    # eller en bluff, aldrig "unseen".
    assert entry.to_dict()["bluff"] is (not entry.truth)

    stats = match._player_stats(session.log, [p.name for p in players])
    slagger = stats[entry.player_name]
    assert slagger["unseen"] == 0
    assert slagger["truths"] + slagger["bluffs"] == 1


def test_unseen_slag_is_still_possible_and_not_counted_as_bluff():
    # Fintaktiken finns kvar: spelaren kan välja bort titten. Då såg den inte
    # tärningarna, och statistiken bokför påståendet som "unseen" i stället för
    # bluff eller sanning – i spelet döms det av en syn som alla andra.
    players = [
        make_player(k, ScriptedLLM(claims=[44], actions=["slå"], seen=False))
        for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påstående 44 (spelaren tittade)
    entry = session.advance()  # nästa spelare slår utan att titta

    assert entry.action == "slå"
    assert entry.unseen is True

    stats = match._player_stats(session.log, [p.name for p in players])
    slagger = stats[entry.player_name]
    assert slagger["unseen"] == 1
    assert slagger["bluffs"] == 0
    assert slagger["truths"] == 0


def test_unseen_claim_is_described_as_a_claim_like_any_other():
    # Raden ska säga vad påståendet är, inte att det står utanför spelet: en syn
    # dömer det, och är det osant är det en bluff.
    players = [
        make_player(k, ScriptedLLM(claims=[44], actions=["slå"], seen=False))
        for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()
    entry = session.advance()

    assert entry.unseen
    text = " ".join(entry.internal)
    assert "löfte" not in text
    expected = "stämmer med tärningarna" if entry.truth else "är en bluff"
    assert expected in text


def test_unseen_flag_is_serialized():
    # Den som väljer bort titten får flaggan i protokollet.
    players = [
        make_player(k, ScriptedLLM(claims=[44], actions=["slå"], seen=False))
        for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()
    session.advance()

    row = next(r for r in session.to_dict()["log"] if r["action"] == "slå")
    assert row["unseen"] is True


def test_illegal_slag_is_corrected_to_smallest_legal_raise():
    # Utan att titta får spelaren ingen hjälp av tärningarna. Föreslår modellen
    # 66 när påståendet är 44 är påståendet för lågt; det rättas till minsta lagliga höjning.
    players = [
        make_player(k, ScriptedLLM(claims=[44, 66], actions=["slå"], seen=False))
        for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påstående 44
    entry = session.advance()  # slår med ett för lågt påstående

    assert entry.action == "slå"
    assert entry.claim == 33  # minsta lagliga höjning över 44
    assert entry.previous_claim == 44
    assert rules.is_higher(entry.claim, entry.previous_claim)
    assert entry.corrected is True
    # Påståendet som står i sessionen är det korrigerade.
    assert session.to_dict()["pending"]["claim"] == 33


def test_a_corrected_claim_is_judged_against_the_dice():
    """Ett rättat påstående döms mot tärningarna som alla andra.

    Sessionen skrev förut alltid False, så ett rättat påstående som stod sig
    bokfördes som bluff i spelarstatistiken.
    """
    players = [
        make_player(k, ScriptedLLM(claims=[44, 66], actions=["slå"], seen=False))
        for k in ("a", "b")
    ]
    session = Session.new(players)
    session.rng = _FixedRoll((2, 1))  # tärningarna visar Meier, alltså 21
    session.advance()  # påstående 44
    entry = session.advance()  # för lågt påstående rättas till 33

    assert entry.corrected is True
    assert entry.claim == 33
    assert entry.shown == 21
    assert entry.truth is True


def test_enforced_claim_is_judged_against_the_dice():
    """Ett påstående som sessionen själv rättar döms mot tärningarna.

    ``_enforce_claim`` satte förut alltid truth=False, så ett rättat påstående
    som stod sig bokfördes som bluff. Här säger spelaren 43 mot 44, vilket är
    för lågt, och rättas till 33 — som är sant mot Meier.
    """
    players = [make_player(k, ScriptedLLM()) for k in ("a", "b")]
    session = Session.new(players)
    ann = Announcement(
        dice=(2, 1), shown=21, claim=43, truth=False, line="", reasoning="", role="a"
    )

    fixed = session._enforce_claim(ann, previous_claim=44)

    assert fixed.claim == 33
    assert fixed.corrected is True
    assert fixed.truth is True


def test_claim_never_decreases_when_slagging():
    players = [
        make_player(k, ScriptedLLM(claims=[44], actions=["slå"])) for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påstående 44
    for _ in range(6):
        state = session.to_dict()
        if state["phase"] == "finished" or state.get("result"):
            break
        entry = session.advance()
        if entry is not None and entry.action == "slå":
            assert entry.previous_claim is not None
            assert rules.is_higher(entry.claim, entry.previous_claim)


def test_forced_raise_is_stopped_if_not_higher():
    # Den som bär påståendet måste höja men föreslår 43, som är lägre än 44.
    players = [
        make_player(k, ScriptedLLM(claims=[44, 43], actions=["skicka"]))
        for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påstående 44
    session.advance()  # skicka -> fullt varv utan syn
    entry = session.advance()  # höjningen rättas till minsta lagliga höjning
    assert entry.action == "höja"
    assert rules.is_higher(entry.claim, entry.previous_claim)
    assert entry.corrected is True


def test_out_player_is_skipped_in_turn_order():
    players = [make_player(k) for k in ("a", "b", "c")]
    session = Session.new(players)
    session.order = [0, 1, 2]
    session.lives = [3, 0, 3]  # spelare 1 är ute
    assert session._next_actor(0) == 2
    assert session._previous_active(0) == 2
    assert session._previous_active(2) == 0


def test_new_round_starts_with_previous_active_before_loser():
    players = [
        make_player(k, ScriptedLLM(claims=[66], actions=["syna"])) for k in ("a", "b", "c")
    ]
    session = Session.new(players)
    session.order = [0, 1, 2]
    session.advance()  # a påstår 66
    session.advance()  # b synar -> någon tappar ett liv

    result = session.result
    assert result is not None
    loser_idx = next(i for i, p in enumerate(players) if p.name == result.loser)
    expected = session._previous_active(loser_idx)
    # Nästa omgång börjar hos spelaren före den som förlorade livet.
    assert session.actor == expected
    last = session.to_dict()["log"][-1]
    assert last["kind"] == "roll"
    assert last["player_name"] == players[expected].name


def test_lives_never_go_negative_on_meier_call():
    # Meier kostar två liv. Med bara ett liv kvar får livet aldrig bli negativt.
    players = [
        make_player(k, ScriptedLLM(claims=[21], actions=["syna"])) for k in ("a", "b")
    ]
    session = Session.new(players, lives=1)
    session.advance()  # påstående Meier
    session.advance()  # syn -> två livs kostnad, men bara ett finns
    assert all(lives >= 0 for lives in session.lives)
    assert session.to_dict()["phase"] == "finished"


def test_call_resolves_lives_and_result():
    players = [
        make_player(k, ScriptedLLM(claims=[66], actions=["syna"])) for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påstående
    entry = session.advance()  # syn

    assert entry.action == "syna"
    assert session.result is not None
    result = session.result
    assert result.claim == 66

    # Utfallet ska följa reglerna för en syn.
    expected = rules.resolve_call(result.claim, result.shown)
    assert result.caller_loses == expected.caller_loses
    assert result.lives == expected.lives
    assert result.loser == (result.caller if expected.caller_loses else result.claimer)

    state = session.to_dict()
    assert state["result"]["claim"] == 66
    total = sum(p["lives"] for p in state["order"])
    assert total == 6 - result.lives

    # Syn-raden bär med sig vem som ansvarade för påståendet (för loggen).
    call_row = next(r for r in state["log"] if r["action"] == "syna")
    assert call_row["holder_name"] == result.holder


def test_meier_call_costs_two_lives():
    players = [
        make_player(k, ScriptedLLM(claims=[21], actions=["syna"])) for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påstående Meier
    session.advance()  # syn
    assert session.result is not None
    assert session.result.lives == 2


def test_run_to_call_reaches_a_call():
    players = [
        make_player(
            k, ScriptedLLM(claims=[11, 22, 33, 44], actions=["skicka", "skicka", "syna"])
        )
        for k in ("a", "b", "c", "d")
    ]
    session = Session.new(players)
    created = session.run_to_call()
    assert session.result is not None
    assert any(e.action == "syna" for e in created)


def test_run_to_round_end_stops_after_a_call():
    players = [
        make_player(k, ScriptedLLM(claims=[11], actions=["syna"])) for k in ("a", "b", "c", "d")
    ]
    session = Session.new(players)
    start_round = session.round
    created = session.run_to_round_end()
    # Synen avslutar omgången och en ny omgång har börjat.
    assert any(e.action == "syna" for e in created)
    assert session.round == start_round + 1


def test_run_to_round_end_starts_a_new_round_with_a_roll():
    players = [
        make_player(k, ScriptedLLM(claims=[11], actions=["syna"])) for k in ("a", "b", "c", "d")
    ]
    session = Session.new(players)
    session.run_to_round_end()
    assert session.step_kind == "roll"
    assert session.to_dict()["log"][-1]["kind"] == "roll"


def test_run_to_end_finishes_the_whole_match():
    players = [
        make_player(k, ScriptedLLM(claims=[11], actions=["syna"])) for k in ("a", "b", "c", "d")
    ]
    session = Session.new(players, lives=1)
    created = session.run_to_end()
    assert session.finished is True
    assert session.to_dict()["phase"] == "finished"
    # Flera omgångar spelades, och en vinnare står kvar.
    assert any(e.action == "syna" for e in created)
    state = session.to_dict()
    assert len([p for p in state["order"] if p["lives"] > 0]) == 1


def test_session_finishes_when_one_player_left():
    players = [
        make_player(k, ScriptedLLM(claims=[66], actions=["syna"])) for k in ("a", "b")
    ]
    session = Session.new(players, lives=1)
    session.advance()  # påstående
    session.advance()  # syn -> någon tappar sitt enda liv
    assert session.finished is True
    assert session.to_dict()["phase"] == "finished"


def test_advance_requires_step_after_stop():
    players = [make_player(k) for k in ("a", "b")]
    session = Session.new(players)
    session.stop()
    assert session.to_dict()["phase"] == "finished"
    with pytest.raises(ValueError):
        session.advance()


def test_roll_is_within_dice_range():
    for _ in range(200):
        a, b = rules.roll()
        assert 1 <= a <= 6 and 1 <= b <= 6


def test_roll_favours_the_long_faces():
    # Avlång tärning: sidorna 3-6 (långytorna) ska komma oftare än 1 och 2.
    rng = random.Random(1234)
    counts = {n: 0 for n in range(1, 7)}
    for _ in range(20000):
        for d in rules.roll(rng):
            counts[d] += 1
    low = counts[1] + counts[2]
    high = counts[3] + counts[4] + counts[5] + counts[6]
    # Jämför mot de vikter koden faktiskt använder, så att testet inte låser
    # en viss modell: (low/2) / (high/4) ska ligga nära w_änd / w_lång.
    expected = rules.FACE_WEIGHTS[0] / rules.FACE_WEIGHTS[2]
    assert high > low
    assert abs((low / 2) / (high / 4) - expected) < 0.02


def test_roll_keeps_odd_and_even_equally_likely():
    # 1 och 2 ligger på ändytorna (en udda, en jämn), 3-6 på långytorna
    # (två udda, två jämna). Därför ska udda och jämn vara lika vanliga.
    rng = random.Random(99)
    odd = even = 0
    for _ in range(20000):
        for d in rules.roll(rng):
            if d % 2:
                odd += 1
            else:
                even += 1
    assert abs(odd - even) / (odd + even) < 0.02


def test_face_weights_sum_and_shape():
    assert len(rules.FACE_WEIGHTS) == 6
    assert rules.FACE_WEIGHTS[0] == rules.FACE_WEIGHTS[1]
    assert rules.FACE_WEIGHTS[2] == rules.FACE_WEIGHTS[5]
    # Vikterna är normaliserade sannolikheter, inte råa vikter.
    assert abs(sum(rules.FACE_WEIGHTS) - 1.0) < 1e-12
    assert rules.FACE_WEIGHTS[2] > rules.FACE_WEIGHTS[0]


# -- Kontrakt mot frontend: fälten måste alltid finnas ----------------------
# Buggen "undefined" i webbappen kom från att dessa fält saknades i vissa steg.


def test_order_entries_always_have_lives():
    players = [make_player(k) for k in ("a", "b", "c", "d")]
    session = Session.new(players)
    for p in session.to_dict()["order"]:
        assert "lives" in p and isinstance(p["lives"], int)
        assert p["name"] and p["role"]


def test_roll_step_pending_has_dice_and_shown():
    players = [make_player(k) for k in ("a", "b")]
    session = Session.new(players)
    state = session.to_dict()
    assert state["step_kind"] == "roll"
    pending = state["pending"]
    assert pending["kind"] == "roll"
    assert isinstance(pending["dice"], list) and len(pending["dice"]) == 2
    assert isinstance(pending["shown"], int)
    assert pending["shown_name"]


def test_action_step_pending_has_claim_claimer_and_dice():
    players = [make_player(k, ScriptedLLM(claims=[44])) for k in ("a", "b")]
    session = Session.new(players)
    session.advance()  # första påståendet -> action-steg
    state = session.to_dict()
    assert state["step_kind"] == "action"
    pending = state["pending"]
    # Både påståendet och tärningarna måste finnas: påståendet är indata till beslutet.
    assert pending["claim"] == 44
    assert pending["claim_name"]
    assert pending["claimer"] == players[session.claimer].name
    assert isinstance(pending["dice"], list) and len(pending["dice"]) == 2
    assert pending["shown_name"]


def test_lap_end_step_pending_has_claim_and_dice():
    players = [
        make_player(k, ScriptedLLM(claims=[44, 33], actions=["skicka"]))
        for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påstående 44
    session.advance()  # skicka -> fullt varv utan syn
    state = session.to_dict()
    assert state["step_kind"] == "lap_end"
    pending = state["pending"]
    assert pending["claim"] == 44
    assert pending["claim_name"]
    assert isinstance(pending["dice"], list) and len(pending["dice"]) == 2


def test_log_starts_with_roll_entry_before_any_claim():
    players = [make_player(k) for k in ("a", "b")]
    session = Session.new(players)
    log = session.to_dict()["log"]
    assert len(log) == 1
    assert log[0]["kind"] == "roll"
    assert log[0]["shown_name"]
    # Ännu inget påstående i loggen.
    assert all(row["kind"] == "roll" for row in log)


def test_new_round_logs_a_fresh_roll_entry():
    players = [
        make_player(k, ScriptedLLM(claims=[66], actions=["syna"])) for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påstående
    session.advance()  # syn -> livsrad, ny omgång, nytt tärningsutfall
    kinds = [row["kind"] for row in session.to_dict()["log"]]
    # roll, action(påstående), action(syna), life(förlorat liv), roll(ny omgång)
    assert kinds == ["roll", "action", "action", "life", "roll"]


def test_run_to_call_log_is_ordered_downward():
    players = [
        make_player(
            k, ScriptedLLM(claims=[11, 22, 33, 44], actions=["skicka", "skicka", "syna"])
        )
        for k in ("a", "b", "c", "d")
    ]
    session = Session.new(players)
    session.run_to_call()
    log = session.to_dict()["log"]
    rounds = [row["round"] for row in log]
    # Omgångsnumret får aldrig gå bakåt: loggen byggs nedåt.
    assert rounds == sorted(rounds)
    # Varje action följer efter ett tärningsutfall.
    assert log[0]["kind"] == "roll"


def test_log_entries_always_have_frontend_fields():
    players = [
        make_player(
            k, ScriptedLLM(claims=[11, 22, 33, 44], actions=["skicka", "skicka", "syna"])
        )
        for k in ("a", "b", "c", "d")
    ]
    session = Session.new(players)
    session.run_to_call()
    log = session.to_dict()["log"]
    # Loggen byggs nedåt: tärningsutfallet kommer före påståendet på det.
    kinds = [row["kind"] for row in log]
    assert kinds[0] == "roll"
    assert kinds[1] == "action"
    for row in log:
        for key in ("kind", "round", "dice", "shown", "shown_name"):
            assert key in row, f"loggposten saknar {key}"
        assert len(row["dice"]) == 2

    for row in log:
        if row["kind"] == "roll":
            # Tärningsutfallet är ren indata: inget påstående.
            assert row["player_name"]
            assert row["claim"] is None
        elif row["kind"] == "life":
            # Livsraden: vem som förlorade och hur många liv som är kvar.
            assert row["player_name"]
            assert row["lives_lost"] >= 1
            assert row["lives_left"] is not None
        else:
            assert row["player_name"]
            assert row["action"]


def _session_with_state(order, lives=(3, 3, 3, 3)):
    players = [make_player(k, ScriptedLLM()) for k in "abcd"]
    session = Session.new(players)
    session.order = list(order)
    session.lives = list(lives)
    session.log.clear()
    return session, players


def test_the_opening_claim_is_not_called():
    # Ingen synar omgångens första påstående: bastaktiken tror på det. Att skicka
    # vidare eller slå får väljas fritt, för slumpen får variera dragen.
    # Regelspelare krävs; manus-LLM:en i den här filen svarar utan policy.
    from meier.agents.roster import make_rule_player

    for seed in range(8):
        session = Session.new(
            [make_rule_player(k) for k in ("axel", "berit", "cecilia")]
        )
        session.rng = random.Random(seed)
        session.run_to_round_end()
        rader = [e for e in session.log if e.kind == "action"]
        assert any(e.situation == "öppning" for e in rader), "ingen öppning loggad"
        for entry in rader:
            if entry.action == "syna":
                assert entry.situation != "öppning", f"seed {seed}: öppningen synad"
        # Raden för ett påstående bär sin egen situation, inte föregångarens.
        for entry in session.log:
            if entry.kind != "action":
                continue
            if entry.action == "påstå":
                assert entry.situation == "öppning"
            elif entry.action == "höja":
                assert entry.situation == "tvingad"


def test_pass_is_unseen_the_dice_never_reach_the_chooser():
    """Den som skickar vidare får inte se tärningarna.

    Att lyfta på locket är att syna. Kunde spelaren titta och sedan skicka
    vidare vore "skicka vidare" en gratis syn. Testet fångar varje anrop till
    ``decide`` och kontrollerar att inget tärningsvärde följer med.
    """
    seen_calls: list[dict] = []

    class Spy:
        def __init__(self, inner):
            self.name = inner.name
            self.role = inner.role
            self._inner = inner

        def announce(self, dice, **kw):
            return self._inner.announce(dice, **kw)

        def announce_full_lap(self, dice, **kw):
            return self._inner.announce_full_lap(dice, **kw)

        def announce_shake(self, dice, **kw):
            return self._inner.announce_shake(dice, **kw)

        def choose_at_lap_end(self, claim, **kw):
            return self._inner.choose_at_lap_end(claim, **kw)

        def decide(self, claim, **kw):
            seen_calls.append({"claim": claim, **kw})
            return self._inner.decide(claim, **kw)

    from meier.agents.roster import make_players

    for _ in range(8):
        players, tracker = make_players(["axel", "berit", "cecilia", "david"])
        session = Session.new([Spy(p) for p in players])
        session.tracker = tracker
        session.run_to_end()

    assert len(seen_calls) > 100, "för få beslut för att testet ska betyda något"
    for call in seen_calls:
        # ``situation`` och ``kliv`` är hur påståendet restes och hur stort det
        # var; ``svar_kvar`` och ``tittade`` är platsen. Allt fyra syns vid bordet.
        # Tärningarna gör det inte.
        assert set(call) == {
            "claim",
            "lives",
            "opponent",
            "situation",
            "kliv",
            "svar_kvar",
            "tittade",
        }, (
            f"beslutsmottagaren fick mer än bordet ser: {sorted(call)}. "
            "Tärningarna får aldrig nå den som väljer handling – att titta är att syna."
        )
        assert isinstance(call["claim"], int)
        assert rules.is_valid_value(call["claim"])
        if call["kliv"] is not None:
            assert call["kliv"] >= 1, "ett kliv är en höjning, alltså minst ett steg"


def test_pass_moves_call_responsibility_to_the_passer():
    # A sätter påståendet, B och C skickar vidare, D synar. Tärningarna visar lägre
    # än påståendet, så den som ansvarar för påståendet förlorar – och det är C, som
    # skickade vidare sist, inte A som satte påståendet från början.
    session, players = _session_with_state([0, 1, 2, 3])
    session.pending_claim = 52
    session.pending_dice = (3, 1)  # visar 31, lägre än 52
    session.claimer = 0
    session.holder = 2  # C skickade vidare sist
    session.actor = 3  # D synar

    session._resolve_call(players[3])

    result = session.result
    assert result.caller_loses is False
    assert result.holder == players[2].name
    assert result.claimer == players[0].name
    assert result.loser == players[2].name
    assert session.lives[2] == 2
    assert session.lives[0] == 3


def test_caller_loses_when_dice_are_high_enough():
    # Påståendet är lågt men tärningarna visar högre: den som synade förlorar.
    session, players = _session_with_state([0, 1, 2, 3])
    session.pending_claim = 31
    session.pending_dice = (5, 2)  # visar 52, högre än 31
    session.claimer = 1
    session.holder = 1
    session.actor = 3

    session._resolve_call(players[3])

    result = session.result
    assert result.caller_loses is True
    assert result.loser == players[3].name
    assert session.lives[3] == 2
    assert session.lives[1] == 3


def test_true_claim_under_the_dice_is_not_booked_as_bluff():
    """Ett sant påstående som ligger under tärningarna är ingen bluff.

    Reglerna dömer på om påståendet ligger över tärningarna, inte på om det är
    lika med dem: 31 mot 52 är sant, och synaren förlorar. Bilden av spelaren
    måste räkna det som en sanning, annars ser den som underspelar eller höjer
    utan att titta ut som en bluffare.
    """
    session, players = _session_with_state([0, 1, 2, 3])
    tracker = OpponentTracker()
    session.tracker = tracker
    session.pending_claim = 31
    session.pending_dice = (5, 2)  # visar 52, högre än 31
    session.claimer = 1
    session.holder = 1
    session.actor = 3

    session._resolve_call(players[3])

    assert session.result.caller_loses is True
    ev = tracker.evidence(session.name_of(1))
    assert ev["revealed_looked"] == 1
    assert ev["bluffs_looked"] == 0


def test_life_loss_is_logged_as_its_own_row():
    session, players = _session_with_state([0, 1, 2, 3])
    session.pending_claim = 52
    session.pending_dice = (3, 1)
    session.claimer = 0
    session.holder = 0
    session.actor = 3

    session._resolve_call(players[3])

    life_rows = [row for row in session.to_dict()["log"] if row["kind"] == "life"]
    assert len(life_rows) == 1
    row = life_rows[0]
    assert row["player_name"] == players[0].name
    assert row["lives_lost"] == 1
    assert row["lives_left"] == 2
    # Livsraden ligger direkt efter synen.
    kinds = [r["kind"] for r in session.to_dict()["log"]]
    assert kinds.index("life") == kinds.index("action") + 1


def test_meier_call_logs_two_lives_lost():
    session, players = _session_with_state([0, 1])
    session.pending_claim = 21  # Meier
    session.pending_dice = (2, 1)  # visar Meier
    session.claimer = 0
    session.holder = 0
    session.actor = 1

    session._resolve_call(players[1])

    life_rows = [row for row in session.to_dict()["log"] if row["kind"] == "life"]
    assert len(life_rows) == 1
    assert life_rows[0]["lives_lost"] == 2
    assert life_rows[0]["lives_left"] == 1


# -- Livsställning och vinnarrad i loggen ----------------------------------


def test_standings_lists_all_players_in_order():
    players = [make_player(k) for k in ("a", "b", "c", "d")]
    session = Session.new(players, lives=3)
    standings = session.to_dict()["standings"]
    assert [p["name"] for p in standings] == [
        session.name_of(i) for i in session.order
    ]
    assert all(p["lives"] == 3 and p["active"] is True for p in standings)


def test_standings_reflect_lives_after_a_call():
    players = [
        make_player(k, ScriptedLLM(claims=[66], actions=["syna"])) for k in ("a", "b", "c")
    ]
    session = Session.new(players, lives=3)
    session.advance()  # påstående
    session.advance()  # syn -> någon tappar ett liv
    standings = {p["name"]: p for p in session.to_dict()["standings"]}
    total = sum(p["lives"] for p in standings.values())
    assert total == 9 - session.result.lives
    # Den som förlorade livet syns med färre liv kvar.
    loser = standings[session.result.loser]
    assert loser["lives"] == 3 - session.result.lives
    assert loser["active"] is True


def test_standings_marks_eliminated_player_inactive():
    players = [
        make_player(k, ScriptedLLM(claims=[66], actions=["syna"])) for k in ("a", "b")
    ]
    session = Session.new(players, lives=1)
    session.advance()  # påstående
    session.advance()  # syn -> någon är ute
    standings = {p["name"]: p for p in session.to_dict()["standings"]}
    out = [p for p in standings.values() if not p["active"]]
    assert len(out) == 1 and out[0]["lives"] == 0


def test_winner_is_none_while_match_runs():
    players = [make_player(k) for k in ("a", "b", "c", "d")]
    session = Session.new(players)
    assert session.to_dict()["winner"] is None


def test_finished_match_logs_a_game_over_row_with_winner():
    players = [
        make_player(k, ScriptedLLM(claims=[66], actions=["syna"])) for k in ("a", "b")
    ]
    session = Session.new(players, lives=1)
    session.advance()  # påstående
    session.advance()  # syn -> matchen är slut
    assert session.finished is True

    state = session.to_dict()
    assert state["phase"] == "finished"
    winner = state["winner"]
    assert winner is not None
    assert winner["name"] in [p.name for p in players]
    assert winner["role"] in ("a", "b")

    # Sista loggraden är vinnarraden och pekar ut rätt spelare.
    last = state["log"][-1]
    assert last["kind"] == "game_over"
    assert last["winner_name"] == winner["name"]
    assert last["winner_role"] == winner["role"]
    assert last["action"] == "slut"


def test_game_over_row_is_last_and_only_one():
    players = [
        make_player(k, ScriptedLLM(claims=[66], actions=["syna"])) for k in ("a", "b", "c")
    ]
    session = Session.new(players, lives=1)
    session.run_to_end()
    kinds = [row["kind"] for row in session.to_dict()["log"]]
    assert kinds.count("game_over") == 1
    assert kinds[-1] == "game_over"


def test_winner_row_is_ignored_by_player_stats():
    # Vinnarraden får inte räknas som en spelåtgärd i statistiken.
    from meier import match as match_mod

    players = [
        make_player(k, ScriptedLLM(claims=[66], actions=["syna"])) for k in ("a", "b")
    ]
    session = Session.new(players, lives=1)
    session.play_to_end()
    # Vinnarraden finns i loggen ...
    assert session.log[-1].kind == "game_over"
    stats = match_mod._player_stats(session.log, [p.name for p in players])
    # ... men räknas inte: summan matchar antalet riktiga action-rader.
    action_rows = [e for e in session.log if e.kind == "action"]
    counted = sum(s["claims"] + s["decisions"] for s in stats.values())
    assert counted == len(action_rows)


def test_every_life_row_carries_a_standings_snapshot():
    # Livsställningen ska finnas med på varje livsrad, inte bara den sista.
    players = [
        make_player(k, ScriptedLLM(claims=[66], actions=["syna"])) for k in ("a", "b", "c")
    ]
    session = Session.new(players, lives=2)
    session.run_to_end()
    life_rows = [r for r in session.to_dict()["log"] if r["kind"] == "life"]
    assert life_rows, "matchen ska ha minst en livsrad"
    for row in life_rows:
        assert row["standings"], "varje livsrad ska ha en livsställning"
        names = [p["name"] for p in row["standings"]]
        assert names == [session.name_of(i) for i in session.order]
        # Livsställningen speglar radens egen livsnivå.
        loser = next(p for p in row["standings"] if p["name"] == row["player_name"])
        assert loser["lives"] == row["lives_left"]


def test_die_model_is_solid_angle():
    """Tärningens vikter ska härledas ur rymdvinkeln, inte ur arean.

    ``DIE_ELONGATION`` är längd/bredd. Med rymdvinkelmodellen blir en långsida
    1,562 gånger så sannolik som en ändyta för samma form. Areamodellen gav
    exakt 1,3 och är borttagen. Testet låser både talet och att det räknas fram
    ur formeln, så att ingen återinför en gissad konstant.
    """
    import math

    assert rules.DIE_ELONGATION == 1.3
    ratio = rules.FACE_WEIGHTS[2] / rules.FACE_WEIGHTS[0]
    assert math.isclose(ratio, 1.5620056285, rel_tol=1e-9)

    # Samma formel som koden, räknad här, ska ge samma vikter.
    def omega(a: float, b: float, d: float) -> float:
        return 4.0 * math.atan(a * b / (d * math.sqrt(a * a + b * b + d * d)))

    end = omega(0.5, 0.5, rules.DIE_ELONGATION / 2)
    side = omega(0.5, rules.DIE_ELONGATION / 2, 0.5)
    total = 2 * end + 4 * side
    for expected, actual in zip(
        (end / total, end / total, side / total, side / total, side / total, side / total),
        rules.FACE_WEIGHTS,
    ):
        assert math.isclose(expected, actual, rel_tol=1e-12)

    # P(21) följer av vikterna: ~2,94 %, inte areamodellens 3,86 %.
    from meier.policy import OUTCOME_P

    assert math.isclose(OUTCOME_P[21], 0.0293988, abs_tol=1e-7)


# -- Loggen: det öppna på raden, det interna i parentes ---------------------


def _entry(**kw):
    base = dict(
        kind="action",
        round=1,
        dice=(6, 3),
        shown=63,
        action="påstå",
        player_name="Cecilia",
        claim=63,
        truth=True,
    )
    base.update(kw)
    return LogEntry(**base)


def _alternativ(**värden) -> list[dict]:
    """Beslutsunderlaget som det ligger i loggen: handling, påstående, tal."""
    return [
        {"action": handling, "claim": claim, "base": tal, "value": tal}
        for handling, claim, tal in (
            ("syna", None, värden.get("syna")),
            ("skicka", 63, värden.get("skicka")),
            ("slå", 64, värden.get("slå")),
        )
        if värden.get(handling) is not None
    ]


def test_a_call_says_why_it_was_made():
    public, internal = describe_entry(
        _entry(action="syna", options=_alternativ(syna=1.04, skicka=0.12, slå=-0.21))
    )
    assert public == "Cecilia synar 63"
    assert internal == [
        "Motivering: syna 1,04, skicka 0,12 och slå −0,21 i spelvärde. Synen vägde tyngst."
    ]


def test_a_pass_says_why_it_was_made():
    _, internal = describe_entry(
        _entry(action="skicka", options=_alternativ(syna=-0.45, skicka=0.05))
    )
    assert (
        "Motivering: syna −0,45 och skicka 0,05 i spelvärde. Att skicka vidare vägde tyngst."
        in internal
    )


def test_a_shake_says_why_it_was_made():
    _, internal = describe_entry(
        _entry(
            action="slå",
            reasoning="Visar 63; påstår 64.",
            accepted_claim=63,
            options=_alternativ(syna=-0.83, skicka=-0.30, slå=0.05),
        )
    )
    # Påståendets egen motivering står kvar, och valet får en egen rad.
    assert "Motivering: Visar 63; påstår 64." in internal
    assert (
        "Motivering: syna −0,83, skicka −0,30 och slå 0,05 i spelvärde. Slaget vägde tyngst."
        in internal
    )


def test_chance_is_named_when_it_decided():
    # Slumpen valde ett sämre drag: då sägs det rakt ut i stället för att
    # låtsas att det valda draget var bäst.
    _, internal = describe_entry(
        _entry(action="slå", accepted_claim=63, options=_alternativ(syna=-0.10, skicka=-0.00, slå=-0.30))
    )
    assert (
        "Motivering: syna −0,10, skicka 0,00 och slå −0,30 i spelvärde. "
        "Slaget vägde 0,30 lägre, men slumpen avgjorde." in internal
    )


def test_chance_names_the_gap_it_bridged():
    # Marginalen dras per svar och kan lyfta vilket svar som helst, även syna över
    # slå. Raden ska då inte kalla ett gap på 0,13 för jämnt.
    _, internal = describe_entry(
        _entry(
            action="slå",
            accepted_claim=63,
            options=_alternativ(syna=-0.03, skicka=-0.11, slå=-0.16),
        )
    )
    assert (
        "Motivering: syna −0,03, skicka −0,11 och slå −0,16 i spelvärde. "
        "Slaget vägde 0,13 lägre, men slumpen avgjorde." in internal
    )


def test_a_response_without_decision_basis_says_nothing_extra():
    # Öppningspåståendet vägde inga alternativ; då ska ingen motivering hittas på.
    _, internal = describe_entry(_entry())
    assert not any(n.startswith("Motivering: ") for n in internal)


def test_roll_row_hides_the_dice_in_the_parenthesis():
    public, internal = describe_entry(_entry(kind="roll", action="slag"))
    assert public == "Cecilia slår"
    assert internal == ["Slog ⚅⚂ 63"]
    assert "63" not in public


def test_reroll_is_public_but_the_dice_are_not():
    public, internal = describe_entry(_entry(kind="roll", action="slag", reroll=True))
    assert public == "Cecilia slår om"
    assert internal == ["Slog ⚅⚂ 63"]


def test_looked_claim_puts_the_claim_on_the_line_and_the_verdict_inside():
    public, internal = describe_entry(_entry())
    assert public == "Cecilia tittar på tärningarna och påstår 63"
    assert internal == ["Påstår sant."]


def test_unseen_claim_says_so_on_the_line_and_does_not_judge_it():
    public, internal = describe_entry(
        _entry(action="slå", claim=66, truth=False, unseen=True, accepted_claim=63,
               previous_claim=63)
    )
    assert public == "Cecilia påstår 66 utan att titta på tärningarna"
    assert "Var tvungen att påstå över 63." in internal
    assert "Påstår bluff." not in internal
    assert "Påstår sant." not in internal


def test_full_lap_raise_explains_the_lap_and_the_choice():
    public, internal = describe_entry(
        _entry(
            action="höja",
            claim=63,
            previous_claim=31,
            choice_line="Jag tittar på tärningarna.",
            choice_reasoning="Försiktig profil: tittar på tärningarna.",
        )
    )
    assert public == "Cecilia tittar på tärningarna och påstår 63"
    assert internal[0].startswith("Bägaren hade gått ett helt varv")
    assert "Val: tittade. Försiktig profil: tittar på tärningarna." in internal


def test_send_on_keeps_the_claim_public_and_the_dice_inside():
    public, internal = describe_entry(_entry(action="skicka"))
    assert public == "Cecilia skickar vidare 63"
    assert any("Tärningarna visar" in note for note in internal)


def test_call_is_public_and_leaves_the_reveal_to_the_call_box():
    public, internal = describe_entry(_entry(action="syna"))
    assert public == "Cecilia synar 63"
    # Bara de tre alternativen – tärningarna och facit hör till synrutan.
    assert internal == ["Kunde välja: syna, skicka eller slå."]


def test_life_and_game_over_rows_are_public():
    public, internal = describe_entry(
        _entry(kind="life", action="liv", lives_lost=1, lives_left=2)
    )
    assert public == "Cecilia förlorar 1 liv – 2 kvar"
    assert internal == []

    public, internal = describe_entry(
        _entry(kind="game_over", action="slut", winner_name="David")
    )
    assert public == "David vinner matchen"
    assert internal == []


def test_every_log_row_from_a_played_session_has_a_public_line():
    players = [make_player(k, ScriptedLLM()) for k in ("a", "b")]
    session = Session.new(players)
    session.run_to_end()
    rows = session.to_dict()["log"]
    assert rows
    for row in rows:
        assert row["public"], row
        if row["kind"] == "roll":
            assert "⚅" not in row["public"] and "⚂" not in row["public"]
            assert row["internal"], "tärningarna ska stå i parentesen"


def test_assessment_is_none_until_the_match_is_finished():
    players = [make_player(k, ScriptedLLM()) for k in ("a", "b")]
    session = Session.new(players)
    assert session.to_dict()["assessment"] is None

    session.run_to_end()
    rows = session.to_dict()["assessment"]
    assert [row["agent"] for row in rows] == [session.name_of(i) for i in session.order]


def test_assessment_explains_a_player_who_does_not_use_the_picture():
    players = [make_player(k, ScriptedLLM()) for k in ("a", "b")]
    session = Session.new(players)
    session.run_to_end()

    for row in session.to_dict()["assessment"]:
        assert row["reads"] is False
        assert row["profiles"] == []
        assert "Bedömer, men använder inte bilden" in row["note"]


def _lap_session(claims, actions, steg=8):
    """Session där skriptet tvingar fram ett bestämt förlopp."""
    players = [
        make_player(k, ScriptedLLM(claims=claims, actions=actions)) for k in "abcd"
    ]
    session = Session.new(players)
    for _ in range(steg):
        session.advance()
    return session


def test_three_meier_laps_in_a_row_abort_the_match():
    """Maskinbordet kan snurra: Meier varv efter varv utan att någon synar.

    Vid ett riktigt bord tar tålamodet slut. Tre varv i rad utan livsförlust
    avbryter matchen, och avbrottet står som en egen rad i loggen.
    """
    spelare = [
        make_player(k, ScriptedLLM(claims=[21] * 12, actions=["skicka"] * 12))
        for k in ("a", "b", "c")
    ]
    session = Session.new(spelare)
    session.rng = _FixedRoll((6, 6))
    session.run_to_end()

    varv = [e for e in session.log if e.kind == "lap"]
    avbrott = [e for e in session.log if e.kind == "abort"]
    assert len(varv) == 3, "tre Meier-varv spelades innan avbrottet"
    assert len(avbrott) == 1
    assert session.finished and session.aborted
    assert session.lives == [3, 3, 3], "inget liv stod på spel"
    assert session.log[-1].kind == "abort", "avbrottet är sista raden"
    assert avbrott[0].laps_in_a_row == 3
    assert avbrott[0].public == (
        "Matchen avbryts – 3 Meier-omgångar i rad utan livsförlust"
    )
    assert "snurra vidare" in " ".join(avbrott[0].internal)
    assert session.to_dict()["aborted"] is True


def test_a_life_lost_resets_the_meier_lap_count():
    """Sviten räknas i rad: en syn som kostar liv börjar om från noll.

    Båda spelarna har samma manus, så provet inte hänger på vem som fick
    börja: den som inte öppnar svarar skicka, skicka, syna.
    """
    manus = dict(claims=[21] * 12, actions=["skicka", "skicka", "syna"])
    session = Session.new([make_player("b", ScriptedLLM(**manus)),
                           make_player("c", ScriptedLLM(**manus))])
    session.rng = _FixedRoll((6, 6))
    session.run_to_call()

    varv = [e for e in session.log if e.kind == "lap"]
    assert len(varv) == 2, "två varv gick innan synen"
    assert session.meier_laps_in_a_row == 0
    assert not session.aborted
    assert not session.finished


def test_meier_full_lap_ends_the_round_without_lives():
    """Ett Meier-påstående som går ett helt varv stänger omgången utan livsförlust.

    Det är det andra sättet en omgång kan sluta, vid sidan av syn. Raden ska
    säga vad som hände och vilka som avstod, så att analysen kan svara på vem
    som lät Meier gå vidare.
    """
    from meier import protocol

    session = _lap_session([41, 21], ["slå"] + ["skicka"] * 40)
    lap = [e for e in session.log if e.kind == "lap"]
    assert len(lap) == 1, "Meier-varvet ska skrivas som en egen rad i loggen"
    entry = lap[0]
    assert entry.claim == rules.MEIER
    assert entry.passes == 3
    assert len(entry.declined) == 3
    assert "helt varv" in entry.public
    assert session.lives == [3, 3, 3, 3], "ett Meier-varv kostar inga liv"
    assert session.round == 2, "omgången ska räknas upp"

    index = next(i for i, e in enumerate(session.log) if e is entry)
    efter = session.log[index + 1]
    assert (efter.kind, efter.player_name) == ("roll", entry.player_name), (
        "samma spelare slår om och börjar nästa omgång"
    )

    rows = protocol.round_rows([e.to_dict() for e in session.log])
    assert rows[0]["ended_by"] == "meier_varv"
    assert rows[0]["declined"] == entry.declined
    assert rows[0]["sista"] is False


def test_full_lap_below_meier_stays_in_the_same_round():
    """Ett varv med ett lägre påstående tvingar en höjning i samma omgång."""
    session = _lap_session([41, 52], ["skicka"] * 40)
    assert session.round == 1, "bara Meier-varvet stänger omgången"
    assert not [e for e in session.log if e.kind == "lap"]


# -- Bordet som agenterna får se --------------------------------------------
def _rad(**kw):
    from meier.session import LogEntry

    grund = dict(kind="action", round=1, dice=(3, 1), shown=31)
    grund.update(kw)
    return LogEntry(**grund)


def test_round_text_collapses_consecutive_passes():
    """Långa varv blir oläsliga. Två som skickar vidare ska bli en sats, inte två."""
    from meier.session import Session

    rader = [
        _rad(action="påstå", player_name="Axel", claim=52, situation="öppning"),
        _rad(action="skicka", player_name="Berit"),
        _rad(action="skicka", player_name="Cecilia"),
        _rad(action="höja", player_name="Axel", claim=53),
    ]
    text = Session._round_text(None, 1, rader)

    assert text.count("skickade vidare") == 1
    assert "2 skickade vidare (Berit, Cecilia)" in text


def test_round_text_reveals_the_dice_only_after_a_call():
    """Tärningarna är offentliga först när locket lyfts. Historiken ska visa facit."""
    from meier.session import Session

    rader = [
        _rad(action="påstå", player_name="Berit", claim=52, situation="öppning"),
        _rad(action="syna", player_name="Axel", accepted_claim=52),
        _rad(kind="life", action="liv", player_name="Berit", shown=43, lives_lost=1, lives_left=2),
    ]
    text = Session._round_text(None, 1, rader)

    assert "tärningarna visade 43" in text
    assert "en bluff" in text
    assert "Berit förlorade 1 liv och har 2 kvar" in text


def test_round_text_shortens_a_very_long_round():
    from meier.session import Session

    rader = [_rad(action="påstå", player_name="Axel", claim=31, situation="öppning")]
    for i in range(12):
        rader.append(_rad(action="höja", player_name="Axel", claim=32 + i))
    text = Session._round_text(None, 1, rader)

    assert "…" in text
    assert text.count("måste höja") < 12


def test_table_view_shows_lives_and_finished_rounds():
    """Vyn ska bära liv, omgångsnummer och de senaste omgångarna — och inget mer."""
    from meier.agents.roster import make_rule_player

    session = Session.new([make_rule_player("axel"), make_rule_player("berit")])
    session.play_to_end()
    vy = session.table_view()

    assert vy.round == session.round
    assert [namn for namn, _ in vy.lives] == [p.name for p in session.players]
    assert vy.events  # minst en färdigspelad omgång
    assert all(händelse.text.startswith("Omgång ") for händelse in vy.events)


def test_the_line_names_all_three_answers_in_a_fixed_order():
    # Den som läser loggen ska se hela vägningen, inte bara det valda.
    _, internal = describe_entry(
        _entry(action="skicka", options=_alternativ(syna=0.31, skicka=0.42, slå=0.08))
    )
    rad = next(n for n in internal if n.startswith("Motivering: "))
    assert "syna 0,31" in rad
    assert "skicka 0,42" in rad
    assert "slå 0,08" in rad
    assert rad.index("syna") < rad.index("skicka") < rad.index("slå")


def test_a_tie_in_the_written_numbers_names_the_chance():
    # Slaget valdes trots att skicka var högst, och de utskrivna talen är lika.
    # Då ska raden säga att det var jämnt i stället för att peka ut en vinnare.
    _, internal = describe_entry(
        _entry(
            action="slå",
            accepted_claim=63,
            options=_alternativ(syna=-0.40, skicka=-0.30, slå=-0.301),
        )
    )
    rad = next(n for n in internal if n.startswith("Motivering: "))
    assert rad.endswith("Slaget och att skicka vidare vägde jämnt, och slumpen avgjorde.")


def test_an_llm_response_lists_the_three_answers():
    # Utan värden finns ingen vägning, men loggen ska visa vad som stod till buds.
    _, internal = describe_entry(_entry(action="skicka"))
    assert "Kunde välja: syna, skicka eller slå." in internal


def test_an_llm_response_at_meier_lists_two():
    _, internal = describe_entry(_entry(action="skicka", claim=21))
    assert "Kunde välja: syna eller skicka. 21 – Meier kan inte slås över." in internal


def test_no_log_line_uses_the_old_word():
    # Ordet förklarar ingenting för den som läser loggen.
    rader = []
    for handling in ("syna", "skicka", "slå"):
        rader += describe_entry(
            _entry(
                action=handling,
                accepted_claim=63,
                options=_alternativ(syna=0.10, skicka=0.05, slå=-0.02),
            )
        )[1]
    gammalt = "bru" + "s"  # ordet är förbjudet i källkoden, se docs/begrepp.md
    assert not any(gammalt in rad.lower() for rad in rader)


# -- Bägaren tillbaka: den som satte påståendet får syna --------------------
class _LapEndCaller(MeierPlayerAgent):
    """Spelare som alltid synar när bägaren kommer tillbaka till den.

    Reglerna ger den som satte påståendet två val, syna eller höja. Den här
    spelaren tar alltid synen, så att testet kan visa vem som betalar.
    """

    def choose_at_lap_end(self, claim, **kw):
        return ActionDecision(
            action="syna",
            claim=None,
            line=f"Jag synar {rules.name(claim)}.",
            reasoning="test",
            role=self.role.key,
        )


def _fixed_session(players):
    """Session med känd ordning och kända tärningar.

    ``Session.new`` slumpar ordningen, men det här testet skriptar de två
    spelarna olika och måste veta vem som öppnar. Därför byggs sessionen med
    ordningen satt och tärningarna styrda till 31.
    """
    session = Session(
        players=players,
        order=list(range(len(players))),
        lives=[3] * len(players),
        lives_start=3,
        rng=_FixedRoll((3, 1)),
    )
    for player in session.players:
        player.table_source = session.table_view
    session._prepare_round(starter=session.order[0])
    return session


def test_den_som_bluffat_synar_sitt_eget_pastående_och_den_som_skickade_betalar():
    """Efter ett helt varv bär den som skickade vidare sist påståendet.

    Första spelaren säger 31, som är sant. Den andra måste höja och säger 32,
    som är falskt. Första spelaren skickar vidare och bär då påståendet. Den
    andra får bägaren tillbaka, vet att påståendet var falskt, synar — och den
    första förlorar livet.
    """
    role_a = Role(key="a", name="Spelare-a", description="test", style="spela")
    role_b = Role(key="b", name="Spelare-b", description="test", style="spela")
    a = _LapEndCaller(role=role_a, llm=ScriptedLLM(claims=[31], actions=["skicka"]))
    b = _LapEndCaller(role=role_b, llm=ScriptedLLM(claims=[32, 32], actions=["slå"]))
    session = _fixed_session([a, b])

    session.advance()  # första påståendet: 31, sant
    session.advance()  # andra spelaren slår och säger 32, falskt
    session.advance()  # första spelaren skickar vidare
    assert session.to_dict()["step_kind"] == "lap_end"
    assert session.holder == 0

    entry = session.advance()  # den som bluffat synar sitt eget påstående
    assert entry.action == "syna"
    assert entry.holder_name == a.name

    result = session.result
    assert result is not None
    assert result.claim == 32
    assert result.caller_loses is False
    # Den som skickade vidare sist betalar, inte den som synade.
    assert result.loser == a.name
    assert session.lives[0] == 2
    assert session.lives[1] == 3


# -- Platsen: hur många som kan svara innan bägaren går tillbaka -----------
class _PlatsSpejare(MeierPlayerAgent):
    """Spelare som skriver ned vilken plats den fick när den svarade."""

    def __init__(self, role, llm, logg):
        super().__init__(role=role, llm=llm)
        self.logg = logg

    def decide(self, claim, **kw):
        self.logg.append((self.role.key, kw.get("svar_kvar"), kw.get("tittade")))
        return super().decide(claim, **kw)


def test_varje_svarare_far_sin_plats_raknad_till_den_som_satte_pastendet():
    """Fyra spelare: den som svarar först har tre kvar, den siste har en.

    Ett pass från den siste fullbordar varvet, och då får den som satte
    påståendet bägaren tillbaka med sin kunskap. Det är den platsen reglerna kan
    tala om.
    """
    logg: list[tuple[str, int | None, bool | None]] = []
    roller = []
    for nyckel in ("a", "b", "c", "d"):
        role = Role(key=nyckel, name=f"Spelare-{nyckel}", description="test", style="spela")
        roller.append(_PlatsSpejare(role, ScriptedLLM(claims=[52], actions=["skicka"]), logg))
    session = _fixed_session(roller)

    session.advance()  # första spelaren öppnar omgången
    while session.to_dict()["step_kind"] != "lap_end":
        session.advance()

    # Öppningen frågar ingen, så loggen börjar hos första svararen.
    assert logg == [("b", 3, True), ("c", 2, True), ("d", 1, True)]


def test_a_call_at_the_lap_end_is_marked_as_the_players_own(monkeypatch):
    """Egen syn efter ett helt varv ska gå att skilja från alla andra synar.

    Analysen behöver veta att synaren själv satte påståendet, och om spelaren
    hade tittat: annars går en säker syn och en chansning inte att skilja åt.
    """
    monkeypatch.setattr(rules, "roll", lambda rng=None: (3, 1))  # 31 under 44
    players = [
        make_player(k, ScriptedLLM(claims=[44], actions=["skicka"])) for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påståendet 44
    session.advance()  # motståndaren skickar vidare -> bägaren tillbaka
    assert session.to_dict()["step_kind"] == "lap_end"

    synare = session.players[session.claimer]
    val = ActionDecision(
        action="syna",
        claim=None,
        line="Jag synar.",
        reasoning="test",
        role=synare.role.key,
    )
    synare.choose_at_lap_end = lambda *a, **k: val
    entry = session.advance()

    assert entry.action == "syna"
    assert entry.lap_end is True
    assert entry.knew_false is True, "spelaren hade tittat och visste att 44 var falskt"
    assert "visste att påståendet var falskt" in " ".join(entry.internal)


def test_a_forced_raise_after_the_lap_is_marked_too(monkeypatch):
    """Även höjningen efter ett fullt varv hör till varvet, inte till ett slag."""
    monkeypatch.setattr(rules, "roll", lambda rng=None: (4, 4))  # 44: påståendet är sant
    players = [
        make_player(k, ScriptedLLM(claims=[44, 33], actions=["skicka"]))
        for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()  # påståendet 44
    session.advance()  # skicka -> fullt varv
    entry = session.advance()

    assert entry.action == "höja"
    assert entry.lap_end is True
    assert entry.knew_false is False, "spelaren tittade och visste att 44 var sant"


def test_an_ordinary_call_carries_no_lap_end_mark():
    """En vanlig syn är inte en egen syn, och ska inte märkas som en."""
    players = [
        make_player(k, ScriptedLLM(claims=[44], actions=["syna"])) for k in ("a", "b")
    ]
    session = Session.new(players)
    session.advance()
    entry = session.advance()
    assert entry.action == "syna"
    assert entry.lap_end is False
    assert entry.knew_false is None
