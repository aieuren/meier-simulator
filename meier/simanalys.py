"""Analys av simuleringskörningarna.

Simuleringsfilen har en rad per simulering: den dragna profilen, taktiken och
nyckeltalen för varje spelare. Det är en annan sak än ett matchprotokoll – det
finns inga matcher, inga drag och inga omgångar – så tabellerna här är egna och
frågespråket (:mod:`meier.query`) är detsamma.

=================  ==========================================================
``simulation``      en rad per simulering
``sim_player``      en rad per spelare och simulering
=================  ==========================================================

Frågan som materialet kan svara på är av ett annat slag än i matchanalysen:
inte "vem vinner och hur" utan "håller en profil över många dragningar". Därför
är det egna tabeller och en egen överblick, men samma flöde: modellen föreslår
frågor, de körs här på hela materialet, och modellen skriver svaret med
siffrorna framför sig.
"""

from __future__ import annotations

import json
from typing import Any

from . import analysis, simulering, tables as tables_module
from .llm import LLMClient

#: Tabellernas innehåll: korn, kolumner, typ och vad kolumnen betyder.
TABLES: dict[str, dict[str, Any]] = {
    "simulation": {
        "grain": "en rad per simulering",
        "columns": [
            ("source", "text", "filen simuleringen kom från"),
            ("simulation", "int", "simuleringens nummer i körningen"),
            ("matches", "int", "antal spelade matcher i simuleringen"),
            ("lives", "int", "liv per spelare vid start"),
            ("aborted", "int", "matcher som avbröts: tre Meier-varv i rad utan livsförlust"),
            ("dropouts", "int", "matcher som inte spelades klart"),
            ("players", "int", "antal spelare vid bordet"),
            ("started_at", "float", "starttid som epoch (UTC)"),
            ("duration_s", "float", "körningens längd i sekunder"),
            ("top_player", "text", "spelaren med flest vinster i simuleringen"),
            ("top_wins", "int", "hur många vinster den spelaren hade"),
        ],
    },
    "sim_player": {
        "grain": "en rad per spelare och simulering",
        "columns": [
            ("source", "text", "filen simuleringen kom från"),
            ("simulation", "int", "simuleringens nummer i körningen"),
            ("player", "text", "spelarens namn"),
            ("role", "text", "rollen vid bordet: axel eller slump1–slump4"),
            ("is_random", "bool", "spelarens fyra tal drogs för den här simuleringen"),
            ("caution", "float", "dragen försiktighet (0–1)"),
            ("statistics_trust", "float", "dragen statistikvikt (0–1)"),
            ("unpredictability", "float", "dragen oförutsägbarhet (0–1)"),
            ("opponent_profiling", "float", "dragen motståndarprofilering (0–1)"),
            ("tactic", "text", "taktiken profilen spelade med"),
            ("matches", "int", "antal matcher spelaren var med i"),
            ("wins", "int", "antal matcher spelaren vann"),
            ("win_rate", "float", "andel av matcherna spelaren vann"),
            ("bluff_rate", "float", "andel av spelarens påståenden som var osanna"),
            ("call_rate", "float", "andel synar av spelarens beslut"),
            ("call_success_rate", "float", "andel av synarna som var rätt"),
            ("won_most", "bool", "delade högsta antalet vinster i simuleringen"),
        ],
    },
}


def is_row(obj: Any) -> bool:
    """Är posten en simuleringsrad i en version vi kan läsa?"""
    return (
        isinstance(obj, dict)
        and obj.get("typ") == simulering.RAD_TYP
        and obj.get("version") == simulering.RAD_VERSION
    )


def parse_text(text: str) -> tuple[list[dict[str, Any]], int]:
    """Läs JSONL-text och returnera (simuleringsrader, antal överhoppade rader)."""
    rows: list[dict[str, Any]] = []
    skipped = 0
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            skipped += 1
            continue
        if not is_row(obj):
            skipped += 1
            continue
        rows.append(obj)
    return rows, skipped


def table_schema() -> dict[str, dict[str, Any]]:
    return tables_module.table_schema(TABLES)


def render_schema() -> str:
    return tables_module.render_schema(TABLES)


def _rate(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def build(sources: dict[str, list[dict[str, Any]]]) -> dict[str, list[dict[str, Any]]]:
    """Bygg de två tabellerna ur de inlästa simuleringsraderna."""
    simulations: list[dict[str, Any]] = []
    players: list[dict[str, Any]] = []
    for source, rows in sources.items():
        for row in rows:
            if not is_row(row):
                continue
            spelare = [p for p in (row.get("spelare") or []) if isinstance(p, dict)]
            flest = row.get("flest_vinster") or {}
            top_wins = flest.get("vinster")
            started = row.get("started_at")
            finished = row.get("finished_at")
            simulations.append(
                {
                    "source": source,
                    "simulation": row.get("simulering"),
                    "matches": row.get("matcher") or 0,
                    "lives": row.get("liv"),
                    "aborted": row.get("avbrutna") or 0,
                    "dropouts": row.get("bortfall") or 0,
                    "players": len(spelare),
                    "started_at": started,
                    "duration_s": (
                        round(finished - started, 1)
                        if isinstance(started, (int, float))
                        and isinstance(finished, (int, float))
                        else None
                    ),
                    "top_player": flest.get("namn"),
                    "top_wins": top_wins,
                }
            )
            for p in spelare:
                params = p.get("params") or {}
                vinster = p.get("vinster") or 0
                players.append(
                    {
                        "source": source,
                        "simulation": row.get("simulering"),
                        "player": p.get("namn"),
                        "role": p.get("roll"),
                        "is_random": bool(p.get("slump")),
                        "caution": params.get("caution"),
                        "statistics_trust": params.get("statistics_trust"),
                        "unpredictability": params.get("unpredictability"),
                        "opponent_profiling": params.get("opponent_profiling"),
                        "tactic": p.get("taktik"),
                        "matches": p.get("matcher") or 0,
                        "wins": vinster,
                        "win_rate": p.get("vinst_andel"),
                        "bluff_rate": p.get("bluff_andel"),
                        "call_rate": p.get("syn_andel"),
                        "call_success_rate": p.get("syn_ratt"),
                        # Delad topp ger flera sant. Har ingen vunnit något är
                        # ingen "bäst" – noll vinster säger inget om spelaren.
                        "won_most": bool(top_wins) and vinster == top_wins,
                    }
                )
    return {"simulation": simulations, "sim_player": players}


def build_many(
    sources: dict[str, list[dict[str, Any]]],
) -> dict[str, list[dict[str, Any]]]:
    """Samma som :func:`build`; källan hamnar i ``source``."""
    return build(sources)


def build_digest(sources: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Översikten modellen får tillsammans med datamodellen."""
    table_data = build(sources)
    simulations = table_data["simulation"]
    players = table_data["sim_player"]
    matcher = [s["matches"] for s in simulations]
    per_taktik: dict[str, dict[str, Any]] = {}
    for p in players:
        taktik = p.get("tactic") or "okänd"
        b = per_taktik.setdefault(taktik, {"draws": 0, "matches": 0, "wins": 0})
        b["draws"] += 1
        b["matches"] += p.get("matches") or 0
        b["wins"] += p.get("wins") or 0
    for b in per_taktik.values():
        b["win_rate"] = _rate(b["wins"], b["matches"])
    return {
        "simulations": len(simulations),
        "sources": sorted(sources),
        "matches_total": sum(matcher),
        "matches_min": min(matcher) if matcher else 0,
        "matches_max": max(matcher) if matcher else 0,
        "lives": sorted({s["lives"] for s in simulations if s.get("lives") is not None}),
        "aborted": sum(s["aborted"] for s in simulations),
        "dropouts": sum(s["dropouts"] for s in simulations),
        "players": sorted({p["player"] for p in players if p.get("player")}),
        "random_players": len({p["player"] for p in players if p.get("is_random")}),
        "tactics": per_taktik,
        "table_rows": tables_module.counts(table_data),
        "schema": table_schema(),
    }


def render_digest_text(digest: dict[str, Any]) -> str:
    """Översikten och datamodellen som text för modellen (och för en människa)."""
    lines: list[str] = []
    lines.append("MATERIAL")
    lines.append(
        f"{digest.get('simulations', 0)} simuleringar ur källor: "
        f"{', '.join(digest.get('sources') or []) or 'inga'}"
    )
    if digest.get("simulations"):
        lines.append(
            f"Matcher per simulering: {digest.get('matches_min')}–"
            f"{digest.get('matches_max')} (summa {digest.get('matches_total')})"
        )
        liv = digest.get("lives") or []
        if liv:
            lines.append("Liv per spelare: " + ", ".join(str(v) for v in liv))
        lines.append(
            f"Avbrutna matcher: {digest.get('aborted', 0)}, "
            f"bortfall: {digest.get('dropouts', 0)}"
        )
        namn = digest.get("players") or []
        lines.append(
            f"Spelare: {', '.join(namn) or 'inga'}"
            + (
                f" (varav {digest['random_players']} slumpspelare med ny dragning"
                " i varje simulering)"
                if digest.get("random_players")
                else ""
            )
        )
    rows = digest.get("table_rows") or {}
    lines.append(
        "Tabeller: " + ", ".join(f"{name} {count} rader" for name, count in rows.items())
    )

    tactics = digest.get("tactics") or {}
    if tactics:
        lines.append("")
        lines.append("PER TAKTIK (hela materialet, viktat per match)")
        for taktik in sorted(tactics):
            b = tactics[taktik]
            lines.append(
                f"- {taktik}: {b['draws']} dragningar, {b['matches']} matcher, "
                f"{b['wins']} vinster (vinst% {b['win_rate']})"
            )

    lines.append("")
    lines.append("DATAMODELL")
    lines.append(render_schema())

    lines.append("")
    lines.append("VAD SOM INTE FINNS I TABELLERNA")
    lines.append(
        "- Inga matcher, händelser eller omgångar. En simuleringsrad är en "
        "sammanfattning av en hel simulering, så det går inte att följa ett "
        "enskilt beslut eller en enskild omgång."
    )
    lines.append(
        "- Inga motiveringar. Profilen och taktiken finns, men inte varför "
        "spelaren valde ett visst drag."
    )
    lines.append(
        "- Slumpspelarna är nya dragningar i varje simulering. Jämför profiler "
        "och taktiker, inte personer: samma namn betyder inte samma spelare."
    )
    return "\n".join(lines)


_PLAN_PROMPT = """\
Du är dataanalytiker för tärningsspelet Meier (bluffspel med två tärningar).
Materialet är simuleringskörningar: i varje simulering dras slumpspelarnas fyra
tal (försiktighet, statistiktilltro, oförutsägbarhet, motståndarprofilering) och en
taktik, och
sedan spelas ett antal matcher med den profilen. Du får en datamodell och en
fråga från användaren.

Din uppgift NU är att välja vilka frågor som behövs för att besvara frågan.
Du räknar inte själv: du beskriver frågor som körs mot tabellerna.

Svara ALLTID med ett JSON-objekt och inget annat:
{"queries": [<fråga>, ...], "cannot": <null eller kort mening>}

En fråga är ett objekt:
{"table": "<tabell>", "where": [{"col": "<kolumn>", "op": "==", "value": <värde>}],
 "group": ["<kolumn>", ...], "metrics": [{"fn": "mean", "col": "<kolumn>"}], "limit": 25}

- "table" måste vara en av tabellerna i datamodellen (simulation, sim_player).
- "where" kan utelämnas. Operatorer: ==, !=, <, <=, >, >=, in, not_in.
- "group" är 0–2 grupperingar. Utan group blir det en rad för hela urvalet.
  En gruppering är ett kolumnnamn, eller ett intervall:
  {"col": "caution", "bin": 0.1}. Intervallet ger en kolumn som heter
  caution_bin med etiketter som "0.3–0.4" (halvöppna, [0.3, 0.4), utom det
  översta som slutar vid kolumnens största värde), och rader utan värde hamnar
  i "saknas". Använd det när frågan vill ha en fördelning
  över ett spann, t.ex. de fyra talen indelade i tiondelar.
- "metrics" är 1–4 mått: count, share, mean, median, sum, min, max, std,
  nunique, correlate (correlate kräver "col" och "col2").
- "share" räknar andelen rader där kolumnen är sann, eller lika med "value".
- "order": {"by": "<kolumn eller måttnamn>", "dir": "asc"|"desc"}.

Regler:
- Ställ frågor som svarar på frågan, inte hela datamodellen. Ofta räcker 1–3.
- Gruppera på det du vill jämföra (t.ex. taktik, eller en parameter indelad i
  intervall) och räkna mått, i stället för att lista råa rader.
- "win_rate" finns färdig per spelare och simulering, men vikta gärna med
  "matches" när du jämför taktiker: en simulering med 20 matcher väger mer än
  en med 3.
- Fältet "cannot": sätt det bara om datamodellen saknar det som behövs. Skriv
  då vilken kolumn eller tabell som fattas, och lämna "queries" tom.
- Ställ högst 8 frågor."""

_ANSWER_PROMPT = """\
Du är dataanalytiker för tärningsspelet Meier (bluffspel med två tärningar).
Materialet är simuleringskörningar där slumpspelarnas fyra tal och taktik dras
om för varje simulering. Du får datamodellen, resultatet av de frågor som
kördes mot materialet, och användarens fråga.

Svara ALLTID med ett JSON-objekt och inget annat:
{"answer": "<ditt svar i markdown>", "chart": <diagram eller null>, "followups": ["<fråga>", "<fråga>"], "cannot_answer": <null eller text>}

Fältet "cannot_answer":
- Sätt det till null när resultatet räcker för att svara.
- Sätt det annars till en kort mening om vilken uppgift som fattas, t.ex.
  "Frågan kräver att enskilda beslut finns kvar, men filen har bara en rad per
  simulering". Skriv då också i "answer" vad som ändå går att säga.

Diagrammet ska vara null om inget diagram passar. Annars något av:
- stapel: {"type": "bar", "title": "...", "labels": ["a", "b"], "values": [1, 2]}
- linje:  {"type": "line", "title": "...", "labels": ["a", "b"], "series": [{"name": "x", "values": [1, 2]}]}
- tabell: {"type": "table", "title": "...", "columns": ["A", "B"], "rows": [["1", "2"]]}

Regler:
- Använd bara siffror som finns i resultatet. Hitta inte på data. Räknar du om
  till procent, säg det.
- Skriv kort och konkret på svenska. Ingen inledning, inga ursäkter.
- Var noga med underlaget: få simuleringar säger lite om en taktik. Säg det
  rakt ut i stället för att dra en slutsats av tre dragningar.
- Föreslå 2-3 lämpliga följdfrågor i "followups"."""


def ask(
    table_data: dict[str, list[dict[str, Any]]],
    digest: dict[str, Any],
    question: str,
    *,
    client: LLMClient | None = None,
    max_rounds: int = analysis.MAX_ROUNDS,
) -> dict[str, Any]:
    """Låt en LLM svara på en fråga genom att ställa frågor mot tabellerna."""
    return analysis.ask_tables(
        table_data,
        render_digest_text(digest),
        question,
        schema=TABLES,
        plan_prompt=_PLAN_PROMPT,
        answer_prompt=_ANSWER_PROMPT,
        client=client,
        max_rounds=max_rounds,
    )

