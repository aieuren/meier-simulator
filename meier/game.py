"""Spelmotor för Meier.

Motorn håller ordning på spelare, liv, påståenden och turen, och låter oberoende
agenter spela mot varandra. Varje agent får bara den information en riktig
spelare skulle ha; ingen agent ser de andra agenternas hemliga tärningar.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field

from . import rules
from .agents.player import MeierPlayerAgent


class GameError(RuntimeError):
    pass


@dataclass
class PlayerState:
    name: str
    agent: MeierPlayerAgent
    lives: int = 3
    out: bool = False

    def lose_life(self, n: int) -> None:
        self.lives -= n
        if self.lives <= 0:
            self.lives = 0
            self.out = True


@dataclass
class Turn:
    """En spelares tur: de slår och säger ett påstående."""

    player_index: int
    dice: tuple[int, int]
    shown: int
    claim: int
    line: str
    reasoning: str
    truth: bool


@dataclass
class Game:
    """Ett pågående Meier-spel."""

    players: list[PlayerState]
    rng: random.Random = field(default_factory=random.Random)
    log: list[str] = field(default_factory=list)
    rounds: int = 0
    on_log: "Callable[[str], None] | None" = None

    @classmethod
    def new(cls, agents: list[MeierPlayerAgent]) -> "Game":
        if len(agents) < 2:
            raise GameError("Meier kräver minst två spelare")
        players = [PlayerState(name=a.name, agent=a) for a in agents]
        return cls(players=players)

    def _record(self, text: str) -> None:
        self.log.append(text)
        if self.on_log is not None:
            self.on_log(text)

    @property
    def active(self) -> list[PlayerState]:
        return [p for p in self.players if not p.out]

    def roll(self) -> tuple[int, int]:
        return rules.roll(self.rng)

    def play(self, *, max_rounds: int = 100) -> PlayerState:
        """Spela klart hela spelet och returnera vinnaren."""
        self._record("Spelet börjar. " + ", ".join(f"{p.name} ({p.lives} liv)" for p in self.players))

        starter = 0
        while len(self.active) > 1 and self.rounds < max_rounds:
            self.rounds += 1
            starter = self._play_round(starter)

        winner = self.active[0] if len(self.active) == 1 else max(self.active, key=lambda p: p.lives)
        self._record(f"{winner.name} vinner med {winner.lives} liv kvar!")
        return winner

    def _play_round(self, starter: int) -> int:
        """Spela en omgång. Returnera index för nästa startspelare.

        Turen går i sittordning bland de spelare som är kvar. Den som sätter
        påståendet ("den som påstod") slår och säger ett påstående. När bägaren kommer tillbaka
        till den som påstod ett helt varv senare måste denne höja – eller, om påståendet
        är Meier, slå om och börja en ny omgång.
        """
        active_idx = [i for i, p in enumerate(self.players) if not p.out]
        if starter not in active_idx:
            starter = active_idx[0]
        # Rotera så att startspelaren är först i turen.
        pos0 = active_idx.index(starter)
        order = active_idx[pos0:] + active_idx[:pos0]

        claimer = order[0]
        holder = order[0]  # ansvarig för påståendet (byter vid skicka vidare)
        dice = self.roll()
        shown = rules.read_dice(*dice)
        # Den som sitter näst efter den som påstod är den som först får svara.
        nxt = order[1 % len(order)]
        ann = self.players[claimer].agent.announce(
            dice, opponent=self.players[nxt].name
        )
        claim = ann.claim
        self._record(
            f"Omgång {self.rounds}: {self.players[claimer].name} slår och säger "
            f"{rules.name(claim)} ({ann.line}) [visar {rules.name(shown)}]"
        )

        pos = 1
        turns = 0
        max_turns = 200
        while True:
            turns += 1
            if turns > max_turns:
                # Skyddsnät: ingen ville syna. Tvinga fram en syn så omgången tar slut.
                idx = order[pos % len(order)]
                if idx == claimer:
                    idx = order[(pos + 1) % len(order)]
                self._record(f"  {self.players[idx].name} tvingas syna (omgången tog för lång tid).")
                result = rules.resolve_call(claim, shown)
                loser = holder if not result.caller_loses else idx
                self.players[loser].lose_life(result.lives)
                self._record(f"  Syn! {result.describe()}")
                self._record(
                    f"  {self.players[loser].name} förlorar {result.lives} liv "
                    f"och har nu {self.players[loser].lives} liv."
                )
                return self._previous_active(loser)

            idx = order[pos % len(order)]
            if idx == claimer:
                # Bägaren har gått ett helt varv tillbaka till den som påstod.
                if rules.is_meier(claim):
                    self._record(
                        f"  Bägaren tillbaka hos {self.players[claimer].name} med Meier "
                        "– slår om och börjar ny omgång."
                    )
                    return claimer
                # Tärningarna slås om; den som påstod väljer att titta eller påstå utan att titta.
                dice = self.roll()
                shown = rules.read_dice(*dice)
                responder = order[(order.index(claimer) + 1) % len(order)]
                forced = self.players[claimer].agent.announce_full_lap(
                    dice,
                    previous_claim=claim,
                    opponent=self.players[responder].name,
                )
                claim = forced.claim
                holder = claimer  # den som påstod ansvarar nu för det nya påståendet
                unseen_note = " (utan att titta)" if forced.unseen else ""
                why = f" [{forced.choice_reasoning}]" if forced.choice_reasoning else ""
                self._record(
                    f"  Bägaren tillbaka hos {self.players[claimer].name}, som slår om "
                    f"({rules.name(shown)}) och måste höja till {rules.name(claim)}{unseen_note} "
                    f"({forced.line}).{why}"
                )
                pos += 1
                continue

            player = self.players[idx]
            decision = player.agent.decide(claim, lives=player.lives)
            self._record(f"  {player.name} väljer: {decision.action} ({decision.line})")

            if decision.action == "syna":
                result = rules.resolve_call(claim, shown)
                loser = holder if not result.caller_loses else idx
                self.players[loser].lose_life(result.lives)
                self._record(
                    f"  Syn! {result.describe()} "
                    f"{self.players[loser].name} har nu {self.players[loser].lives} liv."
                )
                if self.players[loser].out:
                    self._record(f"  {self.players[loser].name} är ute!")
                # Bägaren går till föregående spelare, som slår och börjar ny omgång.
                return self._previous_active(loser)

            if decision.action == "slå":
                # Att slå är att skaka bägaren på nytt. Spelaren får lyfta på
                # locket och titta innan den påstår; att avstå är ett eget val.
                dice = self.roll()
                shown = rules.read_dice(*dice)
                responder = order[(order.index(idx) + 1) % len(order)]
                ann = player.agent.announce_shake(
                    dice, previous_claim=claim, opponent=self.players[responder].name
                )
                unseen_note = " (utan att titta)" if ann.unseen else ""
                why = f" [{ann.choice_reasoning}]" if ann.choice_reasoning else ""
                self._record(
                    f"  {player.name} slår om ({rules.name(shown)}) och säger "
                    f"{rules.name(ann.claim)}{unseen_note} ({ann.line}).{why}"
                )
                claim = ann.claim
                claimer = idx
                holder = idx
            elif decision.action == "skicka":
                # Spelaren tar över ansvaret för påståendet.
                holder = idx

            pos += 1

    def _previous_active(self, player_idx: int) -> int:
        """Föregående aktiva spelare i sittordning (för nästa omgångs start)."""
        active_idx = [i for i, p in enumerate(self.players) if not p.out]
        if player_idx in active_idx:
            pos = active_idx.index(player_idx)
            return active_idx[(pos - 1) % len(active_idx)]
        # Spelaren är ute: ta den aktiva spelaren precis före i sittordning.
        for offset in range(1, len(self.players) + 1):
            cand = (player_idx - offset) % len(self.players)
            if not self.players[cand].out:
                return cand
        return active_idx[0]

    def to_dict(self) -> dict:
        return {
            "players": [
                {"name": p.name, "lives": p.lives, "out": p.out, "role": p.agent.role.key}
                for p in self.players
            ],
            "log": self.log,
            "rounds": self.rounds,
        }
