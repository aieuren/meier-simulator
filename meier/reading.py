"""Bedömarens vikter: hur tungt ett avslöjat påstående väger.

Sekreteraren (:class:`meier.opponents.OpponentTracker`) räknar facit per sort,
utan att väga något. Vikten är en tolkning och hör därför hit, inte till
räkningen.
"""

from __future__ import annotations

from dataclasses import dataclass

#: Vikten för ett avslöjat påstående, per sort. Ett fullt varv väger noll: den
#: som måste höja säger inget om sig själv. Ett påstående utan att titta väger
#: hälften: spelaren lovade inget den kunde se, men bluffen syns för bordet.
REVEAL_WEIGHTS = {
    "looked": 1.0,
    "unlooked": 0.5,
    "sent_on": 0.5,
    "full_lap": 0.0,
}


@dataclass(frozen=True)
class Weighted:
    """Vägt antal avslöjade påståenden och vägt antal bluffar."""

    count: float
    bluffs: float


def weighted_reveals(evidence: dict) -> Weighted:
    """Väg sekreterarens faciträkning. Saknade sorter räknas som noll."""
    count = 0.0
    bluffs = 0.0
    for kind, weight in REVEAL_WEIGHTS.items():
        count += weight * (evidence.get(f"revealed_{kind}") or 0)
        bluffs += weight * (evidence.get(f"bluffs_{kind}") or 0)
    return Weighted(count, bluffs)


def bluff_rate(evidence: dict) -> float | None:
    """Bluff-frekvens bland avslöjade påståenden, viktad per sort.

    ``None`` betyder okänt: inget underlag finns.
    """
    weighted = weighted_reveals(evidence)
    if weighted.count <= 0.0:
        return None
    return weighted.bluffs / weighted.count


def weighted_level_counts(
    revealed_by_level: dict, bluffs_by_level: dict, level: int
) -> Weighted:
    """Vägt facit för en påståendenivå, ur sekreterarens nivåtabeller."""
    revealed = revealed_by_level.get(level) or {}
    bluffs = bluffs_by_level.get(level) or {}
    count = 0.0
    hits = 0.0
    for kind, weight in REVEAL_WEIGHTS.items():
        count += weight * (revealed.get(kind) or 0)
        hits += weight * (bluffs.get(kind) or 0)
    return Weighted(count, hits)


def weighted_totals(
    revealed: dict, bluffs: dict
) -> Weighted:
    """Vägt facit över alla nivåer, ur sekreterarens summor per sort."""
    count = 0.0
    hits = 0.0
    for kind, weight in REVEAL_WEIGHTS.items():
        count += weight * (revealed.get(kind) or 0)
        hits += weight * (bluffs.get(kind) or 0)
    return Weighted(count, hits)
