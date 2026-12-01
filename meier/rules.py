"""Regler för tärningsspelet Meier (också kallat Mia, Mire, Kuriki, Kunito).

Två tärningar läses som ett tvåsiffrigt tal med den högsta tärningen först:
2 och 5 blir 52. Alla 21 möjliga utfall har en fast rangordning där 21
("Meier") är högst och 31 är lägst.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

# Rangordning, högst först. Index 0 är Meier (21), index 20 är lägst (31).
RANKING: tuple[int, ...] = (
    21,  # Meier – högst
    11,
    22,
    33,
    44,
    55,
    66,
    65,
    64,
    63,
    62,
    61,
    54,
    53,
    52,
    51,
    43,
    42,
    41,
    32,
    31,  # lägst
)

# value -> rangordningsindex (0 = bäst). Praktiskt för uppslag.
_RANK_INDEX: dict[int, int] = {value: i for i, value in enumerate(RANKING)}

MEIER = 21


#: Tärningens längd delad med dess bredd. 1,0 vore en perfekt kub.
DIE_ELONGATION = 1.3


def _solid_angle(a: float, b: float, distance: float) -> float:
    """Rymdvinkeln för en rektangel med halva sidorna ``a`` och ``b``.

    Rektangeln ligger vinkelrätt mot siktlinjen på avståndet ``distance``.
    """
    return 4.0 * math.atan(a * b / (distance * math.sqrt(a * a + b * b + distance * distance)))


def _face_weights(length: float = DIE_ELONGATION) -> tuple[float, ...]:
    """Vikter per tärningssida 1..6 för en avlång tärning, ur rymdvinkeln.

    Modellen är att en sida landar med en chans som följer dess rymdvinkel från
    tärningens masscentrum. Det är den vanligaste modellen för en kropp som
    kastas slumpmässigt: en yta längre bort från centrum täcker en mindre
    rymdvinkel och blir mindre sannolik.

    Ändytorna (1, 2) är kvadratiska, ``w`` gånger ``w``, och ligger ``L/2`` från
    centrum. Långytorna (3-6) är ``w`` gånger ``L`` och ligger ``w/2`` från
    centrum. Med bredden 1 och längden 1,3 blir förhållandet mellan en långsida
    och en ändyta 1,562, inte 1,3 — areamodellen underskattar hur mycket
    längden spelar in.

    Vikterna är normaliserade så att de summerar till 1 och alltså är
    sannolikheter. Udda och jämn förblir lika sannolika, eftersom 1 och 2
    ligger på ändytorna (en udda, en jämn) och 3-6 på långytorna.
    """
    end = _solid_angle(0.5, 0.5, length / 2)
    side = _solid_angle(0.5, length / 2, 0.5)
    weights = (end, end, side, side, side, side)
    total = sum(weights)
    return tuple(w / total for w in weights)


#: Vikter per tärningssida 1..6. Summan är 1,0.
FACE_WEIGHTS: tuple[float, ...] = _face_weights()


_FACES: tuple[int, ...] = (1, 2, 3, 4, 5, 6)


def roll(rng: random.Random | None = None) -> tuple[int, int]:
    """Slå två avlånga tärningar. Returnerar (tärning 1, tärning 2)."""
    r = rng or random
    a, b = r.choices(_FACES, weights=FACE_WEIGHTS, k=2)
    return a, b


def read_dice(a: int, b: int) -> int:
    """Läs två tärningar som ett tal med den högsta först.

    >>> read_dice(2, 5)
    52
    >>> read_dice(2, 1)
    21
    """
    if not (1 <= a <= 6 and 1 <= b <= 6):
        raise ValueError(f"Tärningarna måste vara mellan 1 och 6, fick {a} och {b}")
    hi, lo = max(a, b), min(a, b)
    return hi * 10 + lo


def dice_from_value(value: int) -> tuple[int, int]:
    """Motsatt riktning av :func:`read_dice`. Returnerar (högsta, lägsta)."""
    if value not in _RANK_INDEX:
        raise ValueError(f"{value} är inte ett giltigt utfall")
    hi, lo = divmod(value, 10)
    return hi, lo


def is_valid_value(value: int) -> bool:
    return value in _RANK_INDEX


def is_meier(value: int) -> bool:
    return value == MEIER


def rank(value: int) -> int:
    """Rangordningsindex för ett utfall. Lägre är bättre (0 = Meier)."""
    try:
        return _RANK_INDEX[value]
    except KeyError:
        raise ValueError(f"{value} är inte ett giltigt utfall") from None


def compare(a: int, b: int) -> int:
    """Jämför två påståenden/utfall.

    Returnerar 1 om ``a`` är högre än ``b``, -1 om lägre och 0 om lika.
    """
    ra, rb = rank(a), rank(b)
    if ra == rb:
        return 0
    return 1 if ra < rb else -1


def is_higher(a: int, b: int) -> bool:
    return compare(a, b) > 0


def is_true_claim(claim: int, shown: int) -> bool:
    """Är påståendet sant, alltså högst vad tärningarna visar?

    Ett påstående på eller under tärningarna kan ingen syna utan att förlora, så
    det är sant. Det gäller även ett *svagare* påstående: att säga 31 när man har
    52 är sant, bara lägre. Bluff är det bara när påståendet ligger över tärningarna.
    """
    return compare(claim, shown) <= 0


def next_higher(value: int) -> int | None:
    """Nästa utfall som är strikt högre än ``value`` (eller None om högst)."""
    idx = rank(value)
    if idx == 0:
        return None
    return RANKING[idx - 1]


def higher_options(value: int) -> list[int]:
    """Alla utfall som är strikt högre än ``value``."""
    return list(RANKING[: rank(value)])


def name(value: int) -> str:
    """Läsbart namn för ett utfall."""
    if value == MEIER:
        return "21 – Meier"
    return str(value)


_FACE_GLYPHS: tuple[str, ...] = ("", "⚀", "⚁", "⚂", "⚃", "⚄", "⚅")


def faces(a: int, b: int) -> str:
    """Tärningarna som tecken, högsta först – samma ordning som ``read_dice``."""
    return f"{_FACE_GLYPHS[max(a, b)]}{_FACE_GLYPHS[min(a, b)]}"


def format_dice(a: int, b: int) -> str:
    return f"{read_dice(a, b)} ({max(a, b)} och {min(a, b)})"


@dataclass(frozen=True)
class CallResult:
    """Resultatet av att någon synar ett påstående."""

    claim: int
    shown: int
    caller_loses: bool  # True om den som synade förlorar, annars den som påstod
    lives: int  # antal liv som förloras (1 eller 2)

    @property
    def loser(self) -> str:
        return "caller" if self.caller_loses else "claimer"

    def describe(self) -> str:
        who = "den som synade" if self.caller_loses else "den som påstod"
        return (
            f"Tärningarna visar {name(self.shown)} mot påståendet {name(self.claim)}. "
            f"{who.capitalize()} förlorar {self.lives} liv."
        )


def resolve_call(claim: int, shown: int) -> CallResult:
    """Avgör en syn (ett "call").

    - Visar tärningarna lägre än det sagda förlorar föregående spelare (den som påstod).
    - Är värdet samma eller högre förlorar den som synade.
    - Meier kostar dubbelt: om påståendet är Meier, eller om tärningarna visar Meier
      när någon synar, förloras två liv i stället för ett.
    """
    if not is_valid_value(claim):
        raise ValueError(f"{claim} är inte ett giltigt påstående")
    if not is_valid_value(shown):
        raise ValueError(f"{shown} är inte ett giltigt utfall")

    # Lägre visat värde än påståendet -> den som påstod förlorar.
    caller_loses = compare(shown, claim) >= 0

    double = is_meier(claim) or is_meier(shown)
    lives = 2 if double else 1

    return CallResult(claim=claim, shown=shown, caller_loses=caller_loses, lives=lives)


def lives_for_meier(value: int) -> int:
    """Meier kostar dubbelt."""
    return 2 if is_meier(value) else 1
