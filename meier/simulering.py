"""Spelarsimuleringar: många simuleringar, med ny dragning av slumpspelarna i varje.

En matchserie drar slumpspelarnas profiler **en gång** och behåller dem hela
serien, så att seriens siffror går att knyta till en bestämd profil. En
simulering gör tvärtom: varje simulering är en egen serie med egen dragning. Då blir
underlaget många profiler i stället för en, och frågan som går att ställa är om
en uppsättning spelare håller över tid.

Det som sparas är en rad per simulering: den dragna profilen med taktik, och
nyckeltalen med **vinster först**. Matcherna i sig sparas inte. Simuleringen är
till för mönster över många simuleringar, inte för att läsa enskilda matcher — den
detaljnivån finns i matchserien.
"""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any, Callable, Iterator

from .agents.roster import ROSTER
from .match import run_matches, summarize

#: Spelaren som spelar räkneregel i varje simulering.
RÄKNARSPELARE = "axel"


def bordet() -> list[str]:
    """Rollerna som spelar: räkneregelspelaren och alla slumpspelare.

    Bordet väljs inte i gränssnittet. Simuleringen jämför dragna profiler, och då
    ska bordet vara detsamma från körning till körning: Axel mot slumpspelarna,
    som får nya profiler inför varje simulering.
    """
    return [RÄKNARSPELARE] + [
        key
        for key, profil in ROSTER.items()
        if profil.slump and key != RÄKNARSPELARE
    ]


#: En rad per simulering. ``typ`` och ``version`` gör filen läsbar i efterhand, även
#: om raderna byggs ut med fler nyckeltal senare.
RAD_TYP = "simulering"
RAD_VERSION = 1

Progress = Callable[[int, int, int], None]


def filnamn(nu: float | None = None) -> str:
    """Filnamn för en simuleringskörning, med tiden i namnet."""
    t = datetime.fromtimestamp(nu if nu is not None else time.time())
    return f"simuleringar-{t:%Y-%m-%d-%H%M%S}.jsonl"


def _spelare(profiler: list[dict[str, Any]], summary: dict[str, Any]) -> list[dict]:
    """Profilen som gällde i simuleringen, och hur det gick, spelare för spelare."""
    per_roll = summary.get("roles") or {}
    ut = []
    for p in profiler:
        b = per_roll.get(p.get("role")) or {}
        ut.append(
            {
                "roll": p.get("role"),
                "namn": p.get("name"),
                "slump": bool(p.get("slump")),
                "params": p.get("params") or {},
                "taktik": p.get("taktik"),
                "matcher": b.get("games", 0),
                "vinster": b.get("wins", 0),
                "vinst_andel": b.get("win_rate"),
                "bluff_andel": b.get("bluff_rate"),
                "syn_andel": b.get("call_rate"),
                "syn_ratt": b.get("call_success_rate"),
            }
        )
    return ut


def _rad(
    nr: int, records: list[dict], started: float, finished: float, liv: int
) -> dict:
    """En simulering som en rad: profilerna och nyckeltalen, vinster först."""
    summary = summarize(records)
    spelade = [rec for rec in records if not rec.get("failed")]
    profiler = (spelade[0].get("players") if spelade else None) or []
    spelare = _spelare(profiler, summary)
    flest = max(spelare, key=lambda s: s["vinster"], default=None)
    return {
        "typ": RAD_TYP,
        "version": RAD_VERSION,
        "simulering": nr,
        "matcher": len(spelade),
        "liv": liv,
        "avbrutna": (summary.get("aborted") or {}).get("count", 0),
        "bortfall": (summary.get("failed") or {}).get("count", 0),
        "started_at": started,
        "finished_at": finished,
        "spelare": spelare,
        "flest_vinster": (
            {"namn": flest["namn"], "vinster": flest["vinster"]} if flest else None
        ),
    }


def kör_simuleringar(
    *,
    simuleringar: int,
    matcher: int,
    liv: int = 3,
    decide_with_llm: bool = False,
    read_with_llm: bool = False,
    on_progress: Progress | None = None,
) -> Iterator[dict]:
    """Spela ``simuleringar`` simuleringar om ``matcher`` matcher och ge en rad per simulering.

    Bordet är :func:`bordet`, alltså Axel och slumpspelarna. Profilerna dras om
    för varje simulering, eftersom varje simulering är ett eget anrop till
    :func:`~meier.match.run_matches`. En simulering som kastar fel avbryter inte
    de följande: matcher som faller bort räknas i raden som ``bortfall``.
    """

    def _framsteg(nr: int, match_nr: int, antal: int) -> None:
        if on_progress is not None:
            on_progress(nr, match_nr, antal)

    for nr in range(1, simuleringar + 1):
        started = time.time()
        records = [
            rec.to_dict()
            for rec in run_matches(
                bordet(),
                matcher,
                lives=liv,
                decide_with_llm=decide_with_llm,
                read_with_llm=read_with_llm,
                progress=lambda n, antal, _nr=nr: _framsteg(_nr, n, antal),
            )
        ]
        yield _rad(nr, records, started, time.time(), liv)


def sammanstall(rows: list[dict]) -> dict:
    """Summera simuleringarna: matcher och vinster per roll, över alla simuleringar.

    Bara räkning, ingen tolkning. Vinster först, för det är dem en simulering
    jämför.
    """
    per_roll: dict[str, dict] = {}
    for row in rows:
        for s in row.get("spelare") or []:
            roll = s.get("roll")
            if not roll:
                continue
            b = per_roll.setdefault(
                roll,
                {"roll": roll, "namn": s.get("namn"), "simuleringar": 0, "matcher": 0, "vinster": 0},
            )
            b["simuleringar"] += 1
            b["matcher"] += s.get("matcher") or 0
            b["vinster"] += s.get("vinster") or 0
    for b in per_roll.values():
        b["vinst_andel"] = b["vinster"] / b["matcher"] if b["matcher"] else None
    return {
        "simuleringar": len(rows),
        "matcher": sum(row.get("matcher") or 0 for row in rows),
        "spelare": sorted(per_roll.values(), key=lambda b: (-b["vinster"], b["namn"] or "")),
    }
