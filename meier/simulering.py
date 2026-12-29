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

Hela körningen checkas in i loggrepet som en fil, under ``simuleringar/``. Där
ligger simuleringarna för sig, skilda från serieloggarna i roten: en rad per
simulering är ett annat slags innehåll än ett matchprotokoll.
"""

from __future__ import annotations

import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

from . import logrepo
from .agents.roster import ROSTER
from .match import run_matches, summarize

#: Katalogen i loggrepet där körningarna hamnar. Serieloggarna ligger i roten.
MAPPA = "simuleringar"

def map_path(directory: Path | str) -> Path:
    """Katalogen för körningarna, i en klon eller i den lokala katalogen."""
    return Path(directory) / MAPPA


#: Prefix i körningens filnamn. Analysen hoppar över filer med det: en
#: simuleringsrad är inte ett matchprotokoll och ger inga tabeller.
FILPREFIX = "simuleringar-"

#: Spelaren som spelar räkneregel i varje simulering.
RÄKNARSPELARE = "axel"


def bordet() -> list[str]:
    """Standardbordet: räkneregelspelaren och alla slumpspelare.

    Bordet är detsamma från körning till körning om ingen väljer ett annat, så
    att siffrorna går att jämföra: Axel mot slumpspelarna, som får nya profiler
    inför varje simulering. Gränssnittet kan skicka ett eget bord, och då gäller
    det i stället.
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
    """Filnamn för en simuleringskörning, med tiden i namnet.

    Tidsstämpeln skrivs i UTC, som seriernas. Containern kan stå i en annan
    tidszon än den som läser filen, och en stämpel utan zon går då inte att tolka.
    """
    t = datetime.fromtimestamp(nu if nu is not None else time.time(), timezone.utc)
    return f"{FILPREFIX}{t:%Y-%m-%d-%H%M%S}.jsonl"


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
    roller: list[str] | None = None,
    on_progress: Progress | None = None,
) -> Iterator[dict]:
    """Spela ``simuleringar`` simuleringar om ``matcher`` matcher och ge en rad per simulering.

    Bordet är ``roller`` om det ges, annars :func:`bordet`, alltså Axel och
    slumpspelarna. Profilerna dras om för varje simulering, eftersom varje
    simulering är ett eget anrop till :func:`~meier.match.run_matches`. En
    simulering som kastar fel avbryter inte de följande: matcher som faller bort
    räknas i raden som ``bortfall``.
    """
    bord = list(roller) if roller else bordet()

    def _framsteg(nr: int, match_nr: int, antal: int) -> None:
        if on_progress is not None:
            on_progress(nr, match_nr, antal)

    for nr in range(1, simuleringar + 1):
        started = time.time()
        records = [
            rec.to_dict()
            for rec in run_matches(
                bord,
                matcher,
                lives=liv,
                decide_with_llm=decide_with_llm,
                read_with_llm=read_with_llm,
                progress=lambda n, antal, _nr=nr: _framsteg(_nr, n, antal),
            )
        ]
        yield _rad(nr, records, started, time.time(), liv)


def checka_in(path: Path, *, antal: int, matcher: int) -> str:
    """Lägg en färdig körning i loggrepet under :data:`MAPPA` och pusha.

    Körningen checkas in samlad: en fil per körning, med en rad per simulering,
    när alla simuleringar är klara. Filen kopieras, så den lokala kopian och
    nedladdningen finns kvar även om pushen inte går igenom. Returnerar en
    statusrad; fel kastas inte, för körningen är redan klar och sparad lokalt.
    """
    if not logrepo.push_enabled():
        return "Incheckning avstängd (MEIER_LOGS_PUSH=0)."
    repo = logrepo.LogRepo()
    try:
        repo.ensure_clone()
        repo.sync()
    except logrepo.LogRepoError as exc:
        return f"Incheckning avstängd: {exc}"

    namn = path.name
    try:
        katalog = map_path(repo.directory)
        katalog.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, katalog / namn)
    except OSError as exc:
        return f"Incheckning misslyckades: {exc}"

    storlek = f"{antal} simuleringar om {matcher} matcher" if antal != 1 else (
        f"1 simulering om {matcher} matcher"
    )
    return repo.commit_and_push(katalog / namn, f"Meier: {storlek} ({namn})")
