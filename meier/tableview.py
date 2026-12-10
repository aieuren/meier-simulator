"""Bordet sett från en spelares plats: liv, varv och de senaste omgångarna.

Motorn äger sanningen. Den här bilden innehåller bara det som är **offentligt**
vid bordet — vilka som lever, hur många liv de har, vad som sades, vem som
synade och vad tärningarna visade när locket lyftes. Tärningarna under locket,
modellens parametrar och annat som bara en spelare ser finns inte här.

Bilden byggs av :meth:`meier.session.Session.table_view` och skickas till
agenten med varje beslut. Utan den är varje beslut minneslöst: modellen får
veta vems tur det är och vad påståendet lyder, men inte att samma motståndare
bluffade två gånger nyss.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class TableEvent:
    """En färdigspelad omgång, i publika ord."""

    round: int
    text: str


@dataclass(frozen=True)
class TableView:
    """Läget vid bordet när ett beslut ska fattas."""

    #: Omgångsnumret som pågår.
    round: int
    #: Alla spelare och deras liv, i turordning.
    lives: tuple[tuple[str, int], ...] = ()
    #: De senaste färdigspelade omgångarna, äldst först.
    events: tuple[TableEvent, ...] = ()
    #: Vilka som har skickat vidare det påstående som väntar på svar.
    passed: tuple[str, ...] = field(default_factory=tuple)

    @property
    def active(self) -> tuple[str, ...]:
        """Spelarna som fortfarande har liv kvar."""
        return tuple(name for name, lives in self.lives if lives > 0)
