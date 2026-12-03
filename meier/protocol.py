"""Protokollformatet för en spelad match – formen som loggen skrivs i.

Ett protokoll är **en rad JSON per match** (JSONL). Valet är medvetet: posten
skrivs när matchen är klar, filen går att läsa med ögat, diffa i git och läsa
direkt av SQLite eller DuckDB utan konvertering (se ``meier/export.py``).

Posten är **källan**. De städade analystabellerna – en rad per match, spelare,
åtgärd, runda och bedömning – byggs ur den av ``meier/tables.py``. Därför lagras
bara det som inte går att räkna fram: händelserna, spelarnas förmågor,
statistiken, rundraderna och motståndarbilderna. Åtgärdsraderna lämnas åt
analyslagret, som kan härleda dem ur händelserna utan att loggen blir dubbelt
så stor.

Fält som betyder "inget" (``None`` eller tom sträng) skrivs inte alls. Det
halverar filstorleken. Den som läser ska därför använda ``.get(...)`` och tolka en
saknad nyckel som just "inget värt att spara". ``False`` och ``0`` behålls: de
är påståenden om världen, inte tomma fält.
"""

from __future__ import annotations

from typing import Any

#: Namnet som står i varje post. Skiljer ett matchprotokoll från annat skräp.
SCHEMA = "meier-match"

#: Protokollversionen. Höjs när formen ändras; äldre poster läses inte alls.
VERSION = 3

#: Fält som måste finnas i en spelad match. Används för att skilja en post från
#: en trasig rad, inte för att kontrollera varje detalj.
REQUIRED = ("game", "players", "events", "player_stats", "winner_role")


def version_of(obj: Any) -> int | None:
    """Versionen i en post, eller ``None`` om fältet saknas."""
    if not isinstance(obj, dict):
        return None
    value = obj.get("version")
    return value if isinstance(value, int) else None


def is_record(obj: Any) -> bool:
    """Ser posten ut som ett matchprotokoll? (oberoende av version)"""
    return isinstance(obj, dict) and all(key in obj for key in REQUIRED)


def is_supported(obj: Any) -> bool:
    """Kan posten läsas av den här versionen av programmet?

    En misslyckad match (``failed: true``) har ingen speldata men räknas ändå:
    bortfallet ska synas i analysen, inte försvinna tyst.
    """
    if not isinstance(obj, dict):
        return False
    if obj.get("schema") != SCHEMA or version_of(obj) != VERSION:
        return False
    return is_record(obj) or bool(obj.get("failed"))


def compact(value: Any) -> Any:
    """Ta bort nycklar som inte bär något: ``None`` och tom sträng.

    Gäller hela trädet, så att även tomma fält inne i händelser och profiler
    försvinner. ``False`` och ``0`` behålls.
    """
    if isinstance(value, dict):
        return {
            key: compact(item)
            for key, item in value.items()
            if item is not None and item != ""
        }
    if isinstance(value, list):
        return [compact(item) for item in value]
    return value


def mode_of(players: Any) -> str:
    """``policy``, ``llm`` eller ``mixed`` – vem som fattade besluten.

    Axel är alltid regelspelare, så en serie med LLM-spelare blir ``mixed``. Det
    är avsiktligt: ``llm`` ska betyda att varje beslut kom från modellen.
    """
    flags = [bool((p or {}).get("uses_llm")) for p in players or []]
    if not flags or not any(flags):
        return "policy"
    return "llm" if all(flags) else "mixed"


def round_rows(events: Any) -> list[dict[str, Any]]:
    """Sammanfatta händelserna till **en rad per runda**.

    Raderna är byggda för analys: tal i stället för text, så att en runda går
    att gruppera och jämföra utan att gå igenom händelselistan. Tärningsnamn och
    klartext finns kvar i händelserna.

    ``ended_by`` säger hur rundan tog slut: ``syna`` (någon synade),
    ``omkast`` (bägaren gick ett varv och slogs om), ``slut`` (matchen tog slut
    i rundan) eller ``varv`` (ett varv utan syn och utan omkast).
    """
    rows: list[dict[str, Any]] = []
    for event in events or []:
        number = event.get("round")
        if number is None:
            continue
        if not rows or rows[-1]["round"] != number:
            rows.append(
                {
                    "round": number,
                    "dice": event.get("dice"),
                    "start_shown": event.get("shown"),
                    "end_shown": event.get("shown"),
                    "rolls": 0,
                    "actions": 0,
                    "claims": 0,
                    "unseen": 0,
                    "passes": 0,
                    "calls": 0,
                    "lives_lost": 0,
                    "losers": [],
                    "first_claim": None,
                    "last_claim": None,
                    "caller": None,
                    "caller_loses": None,
                    "ended_by": None,
                }
            )
        row = rows[-1]
        row["end_shown"] = event.get("shown")
        kind = event.get("kind")
        if kind == "roll":
            row["rolls"] += 1
            continue
        if kind == "life":
            row["lives_lost"] += int(event.get("lives_lost") or 0)
            loser = event.get("player_name")
            if loser and loser not in row["losers"]:
                row["losers"].append(loser)
            continue
        if kind == "game_over":
            row["ended_by"] = "slut"
            continue
        if kind != "action":
            continue

        row["actions"] += 1
        claim = event.get("claim")
        if claim is not None:
            if row["first_claim"] is None:
                row["first_claim"] = claim
            row["last_claim"] = claim
        action = event.get("action")
        if action in ("påstå", "slå", "höja"):
            row["claims"] += 1
            if event.get("unseen"):
                row["unseen"] += 1
        elif action == "skicka":
            row["passes"] += 1
        elif action == "syna":
            row["calls"] += 1
            row["caller"] = event.get("player_name")
            row["caller_loses"] = bool(event.get("caller_loses"))

    for row in rows:
        if row["calls"]:
            row["ended_by"] = "syna"
        elif row["ended_by"] is None:
            row["ended_by"] = "omkast" if row["rolls"] > 1 else "varv"
    return rows
