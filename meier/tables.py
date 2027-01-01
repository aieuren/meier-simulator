"""Städade analystabeller ur matchprotokollen.

Protokollet är en rad per match med händelser, spelare, statistik och
motståndarbilder. Den formen är bra att skriva, men besvärlig att fråga mot.
Här viks den ut till fem tabeller som var och en har **en rad per sak**:

=================  ==========================================================
``match``           en rad per match
``player_match``    en rad per spelare och match
``action``          en rad per spelåtgärd (påstå, slå, skicka, syna)
``round``           en rad per omgång
``read``            en rad per bedömare, motståndare och tidpunkt
=================  ==========================================================

Tabellerna byggs i minnet ur de inlästa protokollen. De är också det som går
att skriva till SQLite (:func:`write_sqlite`), så att materialet kan analyseras
i valfritt databasverktyg i stället för här.

Namnen på kolumnerna är avsiktligt engelska och korta: de används i
frågespråket (:mod:`meier.query`), och då ska de vara lätta att skriva rätt.
Beskrivningarna i :data:`TABLES` är datamodellen som analysmodellen får se.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable

from . import protocol, rules
from .match import CLAIM_ACTIONS, claim_truth

#: Tabellernas innehåll: korn, kolumner, typ och vad kolumnen betyder.
#: Ordningen är den ordning kolumnerna får i tabellen och i SQLite.
TABLES: dict[str, dict[str, Any]] = {
    "match": {
        "grain": "en rad per match",
        "columns": [
            ("source", "text", "loggfilen matchen kom från"),
            ("game", "int", "matchens nummer i serien"),
            ("failed", "bool", "matchen spelades inte klart"),
            ("aborted", "bool", "matchen avbröts: tre Meier-omgångar i rad utan livsförlust"),
            ("mode", "text", "policy, llm eller mixed – vem som beslutade"),
            ("rounds", "int", "antal omgångar"),
            ("players", "int", "antal spelare"),
            ("lives_per_player", "int", "liv per spelare vid start"),
            ("winner", "text", "vinnarens namn"),
            ("winner_role", "text", "vinnarens roll"),
            ("starter", "text", "vem som började"),
            ("starter_won", "bool", "startspelaren vann"),
            ("duration_s", "float", "matchens längd i sekunder"),
            ("claims", "int", "antal egna påståenden i matchen"),
            ("bluffs", "int", "antal osanna påståenden"),
            ("calls", "int", "antal synar"),
            ("caller_wins", "int", "antal synar där synaren vann"),
            ("unseen", "int", "antal påståenden utan att titta"),
            ("lives_lost", "int", "summa förlorade liv"),
            ("llm_calls", "int", "antal modellanrop"),
            ("tokens", "int", "totala tokens"),
        ],
    },
    "player_match": {
        "grain": "en rad per spelare och match",
        "columns": [
            ("source", "text", "loggfil"),
            ("game", "int", "matchens nummer"),
            ("player", "text", "spelarens namn"),
            ("role", "text", "rollens nyckel"),
            ("profil", "text", "profilens filnyckel"),
            ("position", "int", "plats i spelordningen från början"),
            ("uses_llm", "bool", "spelaren använder en LLM"),
            ("won", "bool", "spelaren vann matchen"),
            ("caution", "float", "förmåga: försiktighet 0–1"),
            ("statistics_trust", "float", "förmåga: hur mycket tärningarna vägs in framför bordets bild"),
            ("unpredictability", "float", "förmåga: hur mycket dragen varieras"),
            ("opponent_profiling", "float", "förmåga: hur mycket motståndarbilden får styra"),
            ("forutseende", "float", "profil: hur mycket av platsen som vägs in i passet"),
            ("lives_at_start", "int", "liv vid start"),
            ("lives_at_end", "int", "liv vid slutet"),
            ("claims", "int", "egna påståenden"),
            ("bluffs", "int", "osanna påståenden"),
            ("truths", "int", "sanna påståenden"),
            ("unseen", "int", "påståenden utan att titta"),
            ("decisions", "int", "svar på andras påståenden (slå/skicka/syna)"),
            ("raises", "int", "höjningar"),
            ("passes", "int", "skicka vidare"),
            ("calls", "int", "synar"),
            ("calls_won", "int", "synar som vann"),
            ("calls_lost", "int", "synar som förlorade"),
            ("lives_lost", "int", "förlorade liv"),
            ("eliminated", "bool", "spelaren slogs ut"),
            ("bluff_rate", "float", "bluffs / claims"),
            ("call_rate", "float", "calls / decisions"),
            ("call_success_rate", "float", "calls_won / calls"),
        ],
    },
    "action": {
        "grain": "en rad per spelåtgärd (inte tärningsslag)",
        "columns": [
            ("source", "text", "loggfil"),
            ("game", "int", "matchens nummer"),
            ("round", "int", "omgångens nummer"),
            ("seq", "int", "åtgärdens ordning i hela matchen"),
            ("round_seq", "int", "åtgärdens ordning inom omgången"),
            ("player", "text", "vem som agerade"),
            ("role", "text", "rollens nyckel"),
            ("action", "text", "påstå, slå, höja, skicka eller syna"),
            ("claim", "int", "påståendet på bordet efter åtgärden"),
            ("claim_steps", "int", "steg över föregående påstående (0 = samma)"),
            ("previous_claim", "int", "påståendet före åtgärden"),
            ("shown", "int", "tärningarna under locket"),
            ("dice_high", "int", "högsta tärningen"),
            ("dice_low", "int", "lägsta tärningen"),
            ("claim_true", "bool", "påståendet var sant mot tärningarna"),
            ("bluff", "bool", "eget påstående som var osant"),
            ("unseen", "bool", "påstod utan att titta"),
            ("actor_lives", "int", "den agerandes liv före åtgärden"),
            ("active_players", "int", "spelare kvar vid tillfället"),
            ("caller_loses", "bool", "vid syn: förlorade synaren"),
            ("holder", "text", "vid syn: den som ansvarade för påståendet"),
            (
                "lap_end",
                "bool",
                "vid syn eller höja: bägaren hade gått ett helt varv tillbaka "
                "till den som påstod",
            ),
            (
                "knew_false",
                "bool",
                "vid fullt varv: visste att påståendet var falskt "
                "(tomt = påstod utan att titta)",
            ),
            ("belief", "float", "regelspelarens tro att synen vinner"),
            ("best_action", "text", "draget med högst väntevärde enligt policyn"),
            ("best_value", "float", "högsta spelvärdet"),
            ("ev_syna", "float", "väntevärde för att syna (före slumpen)"),
            ("ev_skicka", "float", "väntevärde för att skicka (före slumpen)"),
            ("ev_sla", "float", "väntevärde för att slå (före slumpen)"),
            ("ev_chosen", "float", "väntevärdet för det valda draget (före slumpen)"),
            ("noise_cost", "float", "vad slumpen kostade i väntevärde"),
        ],
    },
    "round": {
        "grain": "en rad per omgång och match",
        "columns": [
            ("source", "text", "loggfil"),
            ("game", "int", "matchens nummer"),
            ("round", "int", "omgångens nummer"),
            ("start_shown", "int", "tärningarna när omgången började"),
            ("end_shown", "int", "tärningarna när omgången avgjordes"),
            ("rolls", "int", "antal slag i omgången"),
            ("actions", "int", "antal åtgärder"),
            ("claims", "int", "antal egna påståenden"),
            ("unseen", "int", "påståenden utan att titta"),
            ("passes", "int", "antal skickanden"),
            ("calls", "int", "antal synar"),
            ("lives_lost", "int", "liv som förlorades"),
            ("losers", "text", "vilka som förlorade liv (kommaseparerat)"),
            ("first_claim", "int", "omgångens första påstående"),
            ("last_claim", "int", "omgångens sista påstående"),
            ("caller", "text", "vem som synade"),
            ("caller_loses", "bool", "synaren förlorade"),
            ("ended_by", "text", "syna eller meier_varv"),
            ("declined", "text", "vid meier_varv: vilka som avstod från att syna"),
            ("sista", "bool", "matchen tog slut i omgången"),
        ],
    },
    "read": {
        "grain": "en rad per bedömare, motståndare och match",
        "columns": [
            ("source", "text", "loggfil"),
            ("game", "int", "matchens nummer"),
            ("reader", "text", "vem som bedömer"),
            ("target", "text", "vem som bedöms"),
            ("call_rate", "float", "målets synfrekvens, andel av sina svar (0–1)"),
            ("bluff_rate", "float", "målets blufffrekvens, andel av avslöjade påståenden (0–1)"),
            ("bluff_by_band", "text", "blufffrekvens per påståendeband (0 = lägst)"),
            ("guessed_caution", "float", "bedömarens gissning om målets försiktighet (0–1)"),
            (
                "guessed_statistics_trust",
                "float",
                "bedömarens gissning om målets statistiktilltro (0–1)",
            ),
            (
                "guessed_unpredictability",
                "float",
                "bedömarens gissning om målets oförutsägbarhet (0–1)",
            ),
            (
                "guessed_opponent_profiling",
                "float",
                "bedömarens gissning om målets motståndarprofilering (0–1)",
            ),
            ("predictability", "float", "tror att målet går att läsa (0–1)"),
            ("label", "text", "bedömarens etikett på målet"),
            ("call_confidence", "float", "hur mycket av synbilden som är målets egna svar"),
            ("bluff_confidence", "float", "hur mycket av bluffbilden som är målets egna facit"),
            ("method", "text", "statistik, llm eller bordet – hur bilden togs"),
            ("claims_looked", "int", "påståenden efter egen titt"),
            ("claims_unlooked", "int", "påståenden efter eget slag utan titt"),
            ("claims_sent_on", "int", "påståenden skickade vidare utan titt"),
            ("claims_full_lap", "int", "påståenden efter ett fullt varv"),
            ("revealed", "int", "avslöjade påståenden (facit)"),
            ("revealed_bluffs", "int", "avslöjade bluffar"),
            ("revealed_by_level", "text", "facit per påståendenivå och sort"),
            ("bluffs_by_level", "text", "bluffar per påståendenivå och sort"),
            ("decisions_seen", "int", "beslut bedömaren har sett"),
            ("calls_seen", "int", "synar bedömaren har sett"),
            ("true_predictability", "float", "målets sanna läsbarhet (1 − oförutsägbarhet)"),
            ("true_caution", "float", "målets försiktighet"),
            ("true_statistics_trust", "float", "målets statistiktilltro"),
            ("true_unpredictability", "float", "målets oförutsägbarhet"),
            ("predictability_error", "float", "skattning minus sanning"),
            ("caution_error", "float", "gissad försiktighet minus sann (0–1)"),
            ("statistics_trust_error", "float", "gissad statistiktilltro minus sann (0–1)"),
            ("unpredictability_error", "float", "gissad oförutsägbarhet minus sann (0–1)"),
            (
                "opponent_profiling_error",
                "float",
                "gissad motståndarprofilering minus sann (0–1)",
            ),
        ],
    },
}


def table_schema(
    spec: dict[str, dict[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Datamodellen som en dict: tabell → korn, kolumner, typer."""
    return {
        name: {
            "grain": table["grain"],
            "columns": [
                {"name": c, "type": t, "about": about} for c, t, about in table["columns"]
            ],
        }
        for name, table in (spec or TABLES).items()
    }


def render_schema(spec: dict[str, dict[str, Any]] | None = None) -> str:
    """Datamodellen som text, för analysmodellen och för webbläsaren.

    ``spec`` låter en annan tabellsamling (t.ex. simuleringsraderna) använda
    samma utskrift, så att datamodellen ser likadan ut i båda analysflikarna.
    """
    lines: list[str] = []
    for name, spec in (spec or TABLES).items():
        lines.append(f"{name} – {spec['grain']}")
        for column, kind, about in spec["columns"]:
            lines.append(f"  {column} ({kind}): {about}")
        lines.append("")
    lines.append(
        "Alla talkolumner kan delas in i intervall i en gruppering: "
        '{"col": "<kolumn>", "bin": 0.1} ger kolumnen <kolumn>_bin.'
    )
    return "\n".join(lines).rstrip()


def _rate(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def _round_steps(higher: int | None, lower: int | None) -> int | None:
    if higher is None or lower is None:
        return None
    try:
        return rules.rank(lower) - rules.rank(higher)
    except ValueError:
        return None


def _params_by_name(rec: dict[str, Any]) -> dict[str, dict[str, float]]:
    return {
        p["name"]: (p.get("params") or {})
        for p in rec.get("players") or []
        if p.get("name")
    }


def _match_row(rec: dict[str, Any], source: str) -> dict[str, Any]:
    stats = list((rec.get("player_stats") or {}).values())
    usage = rec.get("usage") or {}
    started = rec.get("started_at")
    finished = rec.get("finished_at")
    duration = None
    if isinstance(started, (int, float)) and isinstance(finished, (int, float)):
        duration = round(float(finished) - float(started), 3)
    events = rec.get("events") or []
    calls = [e for e in events if e.get("action") == "syna"]
    return {
        "source": source,
        "game": rec.get("game"),
        "failed": bool(rec.get("failed")),
        "aborted": bool(rec.get("aborted")),
        "mode": rec.get("mode"),
        "rounds": rec.get("rounds"),
        "players": rec.get("players_count") or len(rec.get("players") or []),
        "lives_per_player": rec.get("lives_per_player"),
        "winner": rec.get("winner"),
        "winner_role": rec.get("winner_role"),
        "starter": rec.get("starter"),
        "starter_won": rec.get("starter") == rec.get("winner"),
        "duration_s": duration,
        "claims": sum(int(s.get("claims") or 0) for s in stats),
        "bluffs": sum(int(s.get("bluffs") or 0) for s in stats),
        "calls": len(calls),
        "caller_wins": sum(1 for e in calls if not e.get("caller_loses")),
        "unseen": sum(int(s.get("unseen") or 0) for s in stats),
        "lives_lost": sum(int(s.get("lives_lost") or 0) for s in stats),
        "llm_calls": int(usage.get("calls") or 0),
        "tokens": int((usage.get("total") or {}).get("total_tokens") or 0),
    }


def _player_rows(rec: dict[str, Any], source: str) -> list[dict[str, Any]]:
    stats = rec.get("player_stats") or {}
    lives = rec.get("lives") or {}
    order = list(rec.get("order") or [])
    rows = []
    for player in rec.get("players") or []:
        name = player.get("name")
        if not name:
            continue
        s = stats.get(name) or {}
        params = player.get("params") or {}
        rows.append(
            {
                "source": source,
                "game": rec.get("game"),
                "player": name,
                "role": player.get("role"),
                "profil": player.get("profil"),
                "position": order.index(name) if name in order else None,
                "uses_llm": bool(player.get("uses_llm")),
                "won": name == rec.get("winner"),
                "caution": params.get("caution"),
                "statistics_trust": params.get("statistics_trust"),
                "unpredictability": params.get("unpredictability"),
                "opponent_profiling": params.get("opponent_profiling"),
                "forutseende": params.get("förutseende"),
                "lives_at_start": player.get("lives_at_start"),
                "lives_at_end": lives.get(name),
                "claims": s.get("claims"),
                "bluffs": s.get("bluffs"),
                "truths": s.get("truths"),
                "unseen": s.get("unseen"),
                "decisions": s.get("decisions"),
                "raises": s.get("raises"),
                "passes": s.get("passes"),
                "calls": s.get("calls"),
                "calls_won": s.get("calls_won"),
                "calls_lost": s.get("calls_lost"),
                "lives_lost": s.get("lives_lost"),
                "eliminated": bool(s.get("eliminated")),
                "bluff_rate": _rate(int(s.get("bluffs") or 0), int(s.get("claims") or 0)),
                "call_rate": _rate(int(s.get("calls") or 0), int(s.get("decisions") or 0)),
                "call_success_rate": _rate(int(s.get("calls_won") or 0), int(s.get("calls") or 0)),
            }
        )
    return rows


def _option_values(options: Any) -> dict[str, float]:
    out: dict[str, float] = {}
    for option in options or []:
        if not isinstance(option, dict):
            continue
        action = option.get("action")
        base = option.get("base")
        if isinstance(action, str) and isinstance(base, (int, float)):
            out[action] = round(float(base), 4)
    return out


def _action_rows(rec: dict[str, Any], source: str) -> list[dict[str, Any]]:
    rows = []
    seq = 0
    round_seq = 0
    current_round = None
    for event in rec.get("events") or []:
        if event.get("kind") != "action":
            continue
        seq += 1
        if event.get("round") != current_round:
            current_round = event.get("round")
            round_seq = 0
        round_seq += 1
        dice = event.get("dice") or []
        high = low = None
        if len(dice) == 2:
            high, low = max(dice), min(dice)
        action = event.get("action")
        truth = claim_truth(event)
        claim = event.get("claim")
        options = _option_values(event.get("options"))
        chosen = None
        if action in options:
            chosen = options[action]
        rows.append(
            {
                "source": source,
                "game": rec.get("game"),
                "round": event.get("round"),
                "seq": seq,
                "round_seq": round_seq,
                "player": event.get("player_name"),
                "role": event.get("player"),
                "action": action,
                "claim": claim,
                "claim_steps": _round_steps(claim, event.get("previous_claim")),
                "previous_claim": event.get("previous_claim"),
                "shown": event.get("shown"),
                "dice_high": high,
                "dice_low": low,
                "claim_true": truth,
                "bluff": (truth is False) if action in CLAIM_ACTIONS and truth is not None else None,
                "unseen": bool(event.get("unseen")),
                "actor_lives": event.get("actor_lives"),
                "active_players": event.get("active_players"),
                "caller_loses": event.get("caller_loses"),
                "holder": event.get("holder_name"),
                "lap_end": bool(event.get("lap_end")),
                "knew_false": event.get("knew_false"),
                "belief": event.get("belief"),
                "best_action": event.get("best_action"),
                "best_value": event.get("best_value"),
                "ev_syna": options.get("syna"),
                "ev_skicka": options.get("skicka"),
                "ev_sla": options.get("slå"),
                "ev_chosen": chosen,
                "noise_cost": event.get("noise_cost"),
            }
        )
    return rows


def _round_rows(rec: dict[str, Any], source: str) -> list[dict[str, Any]]:
    rows = rec.get("round_rows")
    if not rows:
        rows = protocol.round_rows(rec.get("events"))
    return [
        {
            "source": source,
            "game": rec.get("game"),
            "round": row.get("round"),
            "start_shown": row.get("start_shown"),
            "end_shown": row.get("end_shown"),
            "rolls": row.get("rolls"),
            "actions": row.get("actions"),
            "claims": row.get("claims"),
            "unseen": row.get("unseen"),
            "passes": row.get("passes"),
            "calls": row.get("calls"),
            "lives_lost": row.get("lives_lost"),
            "losers": ", ".join(row.get("losers") or []),
            "first_claim": row.get("first_claim"),
            "last_claim": row.get("last_claim"),
            "caller": row.get("caller"),
            "caller_loses": row.get("caller_loses"),
            "ended_by": row.get("ended_by"),
            "declined": ", ".join(row.get("declined") or []),
            "sista": bool(row.get("sista")),
        }
        for row in rows
    ]


def _read_row(
    rec: dict[str, Any],
    source: str,
    *,
    reader: str,
    target: str,
    data: dict[str, Any],
    truth: dict[str, float],
) -> dict[str, Any]:
    profile = data.get("profile") or {}
    evidence = data.get("evidence") or {}
    predictability = profile.get("predictability")
    unpred = truth.get("unpredictability")
    true_pred = None if unpred is None else round(1.0 - float(unpred), 4)
    error = None
    if isinstance(predictability, (int, float)) and true_pred is not None:
        error = round(float(predictability) - true_pred, 4)

    guessed = profile.get("guessed") or {}

    def gissa(trait: str) -> float | None:
        value = guessed.get(trait)
        return round(float(value), 4) if isinstance(value, (int, float)) else None

    def fel(trait: str, sanning: Any) -> float | None:
        gissat = gissa(trait)
        if gissat is None or not isinstance(sanning, (int, float)):
            return None
        return round(gissat - float(sanning), 4)
    return {
        "source": source,
        "game": rec.get("game"),
        "reader": reader,
        "target": target,
        "call_rate": profile.get("call_rate"),
        "bluff_rate": profile.get("bluff_rate"),
        "bluff_by_band": profile.get("bluff_by_band"),
        "guessed_caution": gissa("caution"),
        "guessed_statistics_trust": gissa("statistics_trust"),
        "guessed_unpredictability": gissa("unpredictability"),
        "guessed_opponent_profiling": gissa("opponent_profiling"),
        "predictability": predictability,
        "label": profile.get("kind"),
        "call_confidence": profile.get("call_confidence"),
        "bluff_confidence": profile.get("bluff_confidence"),
        "method": profile.get("source"),
        "claims_looked": evidence.get("claims_looked"),
        "claims_unlooked": evidence.get("claims_unlooked"),
        "claims_sent_on": evidence.get("claims_sent_on"),
        "claims_full_lap": evidence.get("claims_full_lap"),
        "revealed": evidence.get("revealed"),
        "revealed_bluffs": evidence.get("revealed_bluffs"),
        "revealed_by_level": evidence.get("revealed_by_level"),
        "bluffs_by_level": evidence.get("bluffs_by_level"),
        "decisions_seen": evidence.get("decisions"),
        "calls_seen": evidence.get("calls"),
        "true_predictability": true_pred,
        "true_caution": truth.get("caution"),
        "true_statistics_trust": truth.get("statistics_trust"),
        "true_unpredictability": unpred,
        "predictability_error": error,
        "caution_error": fel("caution", truth.get("caution")),
        "statistics_trust_error": fel("statistics_trust", truth.get("statistics_trust")),
        "unpredictability_error": fel(
            "unpredictability", truth.get("unpredictability")
        ),
        "opponent_profiling_error": fel(
            "opponent_profiling", truth.get("opponent_profiling")
        ),
    }


def _read_rows(rec: dict[str, Any], source: str) -> list[dict[str, Any]]:
    truth = _params_by_name(rec)
    rows: list[dict[str, Any]] = []
    for view in rec.get("reads") or []:
        reader = view.get("agent")
        for entry in view.get("profiles") or []:
            target = entry.get("opponent")
            if not reader or not target:
                continue
            rows.append(
                _read_row(
                    rec,
                    source,
                    reader=reader,
                    target=target,
                    data=entry,
                    truth=truth.get(target) or {},
                )
            )
    return rows


def build(records: Iterable[dict[str, Any]], *, source: str = "") -> dict[str, list[dict[str, Any]]]:
    """Bygg alla fem tabellerna ur en samling protokoll."""
    tables: dict[str, list[dict[str, Any]]] = {name: [] for name in TABLES}
    for rec in records:
        if not isinstance(rec, dict):
            continue
        tables["match"].append(_match_row(rec, source))
        if rec.get("failed"):
            continue
        tables["player_match"].extend(_player_rows(rec, source))
        tables["action"].extend(_action_rows(rec, source))
        tables["round"].extend(_round_rows(rec, source))
        tables["read"].extend(_read_rows(rec, source))
    return tables


def build_many(sources: dict[str, list[dict[str, Any]]]) -> dict[str, list[dict[str, Any]]]:
    """Samma som :func:`build`, men per källfil (källan hamnar i ``source``)."""
    merged: dict[str, list[dict[str, Any]]] = {name: [] for name in TABLES}
    for name, records in sources.items():
        part = build(records, source=name)
        for table, rows in part.items():
            merged[table].extend(rows)
    return merged


SQLITE_TYPES = {"int": "INTEGER", "float": "REAL", "bool": "INTEGER", "text": "TEXT"}


def write_sqlite(tables: dict[str, list[dict[str, Any]]], path: str | Path) -> Path:
    """Skriv tabellerna till en SQLite-fil, en tabell per namn.

    Filen blir ett färdigt analysmaterial för valfritt verktyg (DBeaver,
    ``sqlite3``, DuckDB via tillägget, pandas). Den skrivs om från grunden varje
    gång: den är en export, inte en källa.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.unlink()
    conn = sqlite3.connect(target)
    try:
        for name, spec in TABLES.items():
            columns = spec["columns"]
            definition = ", ".join(
                f'"{column}" {SQLITE_TYPES.get(kind, "TEXT")}' for column, kind, _ in columns
            )
            conn.execute(f'CREATE TABLE "{name}" ({definition})')
            rows = tables.get(name) or []
            if rows:
                placeholders = ", ".join("?" for _ in columns)
                values = [
                    [_sqlite_value(row.get(column)) for column, _, _ in columns]
                    for row in rows
                ]
                conn.executemany(
                    f'INSERT INTO "{name}" VALUES ({placeholders})', values
                )
        conn.commit()
    finally:
        conn.close()
    return target


def _sqlite_value(value: Any) -> Any:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float, str)) or value is None:
        return value
    return json.dumps(value, ensure_ascii=False)


def counts(tables: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    """Antal rader per tabell, för översikten."""
    return {name: len(rows) for name, rows in tables.items()}
