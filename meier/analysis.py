"""Analys av insamlade matchprotokoll.

Modulen läser JSONL-filer med matchprotokoll, viker ut dem till analystabeller
(:mod:`meier.tables`) och låter en LLM svara på frågor om materialet **genom att
ställa frågor mot tabellerna** i stället för att få en färdig sammanställning.

Det är skillnaden mot den gamla analysen: i stället för ett tiotal
handskrivna aggregat får modellen datamodellen och ett litet frågespråk
(:mod:`meier.query`). Varje fråga körs här, på hela materialet, så siffrorna i
svaret går att lita på – och varje ny frågetyp fungerar utan ny kod.

Flödet är två steg:

1. Modellen föreslår frågor (tabell, filter, gruppering, mått) utifrån
   datamodellen och en kort överblick.
2. Frågorna körs. Modellen får resultaten och skriver svaret, med siffrorna
   framför sig. Gick en fråga inte att köra får den en omgång till med felet
   framför sig, så att den kan rätta kolumnnamnet i stället för att gissa.
"""

from __future__ import annotations

import json
import threading
from collections import Counter
from pathlib import Path
from typing import Any, Callable

from . import protocol
from . import query
from . import tables as tables_module
from .llm import LLMClient, LLMConfig, LLMError, parse_json_object
from .match import summarize

#: Hur många frågor modellen får ställa per omgång.
MAX_QUERIES = 8

#: Hur många omgångar frågor som får köras innan svaret skrivs.
MAX_ROUNDS = 2


def parse_jsonl_text(text: str) -> tuple[list[dict[str, Any]], int]:
    """Läs JSONL-text och returnera (protokoll, antal överhoppade rader).

    Rader som inte är protokoll i en version vi känner igen hoppas över och
    räknas. Det gör att en gammal logg i listan inte ser ut som en tom logg.
    """
    records: list[dict[str, Any]] = []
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
        if not protocol.is_supported(obj):
            skipped += 1
            continue
        records.append(obj)
    return records, skipped


# -- Överblick och datamodell ----------------------------------------------


def build_digest(sources: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Bygg översikten som modellen får tillsammans med datamodellen."""
    records = [rec for recs in sources.values() for rec in recs]
    played = [rec for rec in records if not rec.get("failed")]
    summary = summarize(records) if records else {"games": 0, "roles": {}}
    table_data = tables_module.build_many(sources)
    modes = Counter(rec.get("mode") or "okänt" for rec in played)
    return {
        "games": len(played),
        "attempted": len(records),
        "failed": len(records) - len(played),
        "sources": sorted(sources),
        "modes": dict(modes),
        "avg_rounds": summary.get("avg_rounds", 0.0),
        "meier_varv": summary.get("meier_varv", 0),
        "meier_varv_share": summary.get("meier_varv_share", 0.0),
        "starter_win_rate": summary.get("starter_win_rate", 0.0),
        "call_outcomes": summary.get("call_outcomes", {}),
        "roles": summary.get("roles", {}),
        "setup": summary.get("setup", {}),
        "tokens": summary.get("tokens", {}),
        "table_rows": tables_module.counts(table_data),
        "schema": tables_module.table_schema(),
    }


def render_digest_text(digest: dict[str, Any]) -> str:
    """Översikten och datamodellen som text för modellen (och för en människa)."""
    lines: list[str] = []
    lines.append("MATERIAL")
    lines.append(
        f"{digest.get('games', 0)} spelade matcher"
        + (
            f" ({digest['failed']} misslyckade räknas separat)"
            if digest.get("failed")
            else ""
        )
        + f", källor: {', '.join(digest.get('sources') or []) or 'inga'}"
    )
    if digest.get("modes"):
        lines.append("Läge: " + ", ".join(f"{k} {v}" for k, v in digest["modes"].items()))
    rows = digest.get("table_rows") or {}
    lines.append(
        "Tabeller: " + ", ".join(f"{name} {count} rader" for name, count in rows.items())
    )
    lines.append(f"Snitt antal omgångar per match: {digest.get('avg_rounds', 0)}")
    lines.append(
        f"Meier-varv (Meier utan syn ett helt varv): {digest.get('meier_varv', 0)}"
        f" av omgångarna ({digest.get('meier_varv_share', 0)})"
    )
    lines.append(
        f"Startspelaren vinner: {digest.get('starter_win_rate', 0)} av matcherna"
    )

    roles = digest.get("roles", {})
    if roles:
        lines.append("")
        lines.append("PER ROLL (hela materialet)")
        for role, b in roles.items():
            lines.append(
                f"- {b.get('name')} ({role}): {b.get('games')} matcher, "
                f"{b.get('wins')} vinster (vinst% {b.get('win_rate')}), "
                f"bluff% {b.get('bluff_rate')}, syn% {b.get('call_rate')}, "
                f"syn lyckas {b.get('call_success_rate')}"
            )
        avstod = [
            f"{b.get('name')} {b['meier_declines']}"
            for b in roles.values()
            if b.get("meier_declines")
        ]
        if avstod:
            lines.append("Avstod från att syna Meier: " + ", ".join(avstod))

    co = digest.get("call_outcomes") or {}
    if co:
        lines.append("")
        lines.append(
            f"SYNAR: synaren vann {co.get('caller_wins', 0)}, "
            f"synaren förlorade {co.get('caller_loses', 0)}"
        )

    lines.append("")
    lines.append("DATAMODELL")
    lines.append(tables_module.render_schema())

    lines.append("")
    lines.append("VAD SOM INTE FINNS I TABELLERNA")
    lines.append(
        "- Inga motiveringar från agenterna. De finns i råloggen, inte i tabellerna."
    )
    lines.append(
        "- Inga händelser utan åtgärd (tärningsslag och livsrader) som egna rader; "
        "tärningarna finns per åtgärd i action.shown."
    )
    lines.append(
        "- Läsbilderna (read) finns en gång per match: spelarna bedömer varandra "
        "när matchen är slut, aldrig mitt i och inte vid varje beslut."
    )
    return "\n".join(lines)


# -- Frågeplanering och svar ------------------------------------------------

_PLAN_PROMPT = """\
Du är dataanalytiker för tärningsspelet Meier (bluffspel med två tärningar).
Du får en datamodell med tabeller och kolumner, och en fråga från användaren.

Din uppgift NU är att välja vilka frågor som behövs för att besvara frågan.
Du räknar inte själv: du beskriver frågor som körs mot tabellerna.

Svara ALLTID med ett JSON-objekt och inget annat:
{"queries": [<fråga>, ...], "cannot": <null eller kort mening>}

En fråga är ett objekt:
{"table": "<tabell>", "where": [{"col": "<kolumn>", "op": "==", "value": <värde>}],
 "group": ["<kolumn>", ...], "metrics": [{"fn": "mean", "col": "<kolumn>"}], "limit": 25}

- "table" måste vara en av tabellerna i datamodellen.
- "where" kan utelämnas. Operatorer: ==, !=, <, <=, >, >=, in, not_in.
- "group" är 0–2 grupperingar. Utan group blir det en rad för hela urvalet.
  En gruppering är ett kolumnnamn, eller ett intervall:
  {"col": "försiktighet", "bin": 0.1}. Intervallet ger en kolumn som heter
  caution_bin med etiketter som "0.3–0.4" (halvöppna, [0.3, 0.4), utom det
  översta som slutar vid kolumnens största värde), och rader utan värde hamnar
  i "saknas". Använd det när frågan vill ha en fördelning
  över ett spann.
- "metrics" är 1–4 mått: count, share, mean, median, sum, min, max, std,
  nunique, correlate (correlate kräver "col" och "col2").
- "share" räknar andelen rader där kolumnen är sann, eller lika med "value".
- "order": {"by": "<kolumn eller måttnamn>", "dir": "asc"|"desc"}.

Regler:
- Ställ frågor som svarar på frågan, inte hela datamodellen. Ofta räcker 1–3.
- Gruppera på det du vill jämföra, och räkna mått i stället för att lista råa rader.
- Behöver du jämföra en skattning med sanningen: read-tabellen har både
  predictability och true_predictability, och predictability_error som är
  skillnaden. Spelarnas gissningar om varandras fyra egenskaper ligger som
  guessed_försiktighet, guessed_statistiktilltro, guessed_oförutsägbarhet och
  guessed_motståndarkoll, med tillhörande *_error mot true_*. Alla är tal
  och går att korrelera. player_match har spelarnas sanna förmågor.
- Fältet "cannot": sätt det bara om datamodellen saknar det som behövs. Skriv
  då vilken kolumn eller tabell som fattas, och lämna "queries" tom.
- Ställ högst 8 frågor."""

_ANSWER_PROMPT = """\
Du är dataanalytiker för tärningsspelet Meier (bluffspel med två tärningar).
Du får en datamodell, resultatet av de frågor som kördes mot materialet, och
användarens fråga.

Svara ALLTID med ett JSON-objekt och inget annat:
{"answer": "<ditt svar i markdown>", "chart": <diagram eller null>, "followups": ["<fråga>", "<fråga>"], "cannot_answer": <null eller text>}

Fältet "cannot_answer":
- Sätt det till null när resultatet räcker för att svara.
- Sätt det annars till en kort mening om vilken uppgift som fattas, t.ex.
  "Frågan kräver att bedömningsbilderna finns per beslut, men de finns bara per omgång".
  Skriv då också i "answer" vad som ändå går att säga.

Diagrammet ska vara null om inget diagram passar. Annars något av:
- stapel: {"type": "bar", "title": "...", "labels": ["a", "b"], "values": [1, 2]}
- linje:  {"type": "line", "title": "...", "labels": ["a", "b"], "series": [{"name": "x", "values": [1, 2]}]}
- tabell: {"type": "table", "title": "...", "columns": ["A", "B"], "rows": [["1", "2"]]}

Regler:
- Använd bara siffror som finns i resultatet. Hitta inte på data. Räknar du om
  till procent, säg det.
- Skriv kort och konkret på svenska. Ingen inledning, inga ursäkter.
- Säg rakt ut när underlaget är för litet för en säker slutsats.
- Föreslå 2-3 lämpliga följdfrågor i "followups"."""


def _client() -> LLMClient:
    """En LLM-klient med större svarsutrymme än spelets (analys kräver mer text)."""
    cfg = LLMConfig.from_env()
    cfg.max_tokens = max(cfg.max_tokens, 2000)
    return LLMClient(config=cfg)


def _clean_chart(chart: Any) -> dict[str, Any] | None:
    """Släpp igenom bara diagram som frontend kan rita."""
    if not isinstance(chart, dict):
        return None
    ctype = chart.get("type")
    if ctype in ("bar", "line"):
        if not isinstance(chart.get("labels"), list):
            return None
    elif ctype == "table":
        if not isinstance(chart.get("columns"), list):
            return None
    else:
        return None
    return chart


def _unwrap_answer(data: dict[str, Any]) -> dict[str, Any]:
    """Vevlar ut ett svar som modellen lagt i ett kodstaket inuti ``answer``.

    Modellen kan svara med ett objekt vars ``answer`` själv är ett JSON-objekt
    i ett kodstaket. Då är det inre objektet det riktiga svaret, och diagrammet
    och följdfrågorna sitter där.
    """
    answer = data.get("answer")
    if not isinstance(answer, str) or not answer.strip().startswith("```"):
        return data
    try:
        inner = parse_json_object(answer)
    except LLMError:
        return data
    if not isinstance(inner.get("answer"), str) or not inner["answer"].strip():
        return data
    for key in ("chart", "followups", "cannot_answer"):
        if data.get(key) in (None, [], "") and inner.get(key) is not None:
            data[key] = inner[key]
    data["answer"] = inner["answer"]
    return data


def plan_queries(
    digest_text: str,
    question: str,
    *,
    llm: LLMClient,
    seen: str = "",
    prompt: str = _PLAN_PROMPT,
) -> dict[str, Any]:
    """Låt modellen föreslå frågor. Returnerar ``{"queries": [...], "cannot": ...}``."""
    user = f"DATAMODELL\n{digest_text}\n\nFRÅGA\n{question}"
    if seen:
        user += (
            "\n\nREDAN KÖRDA FRÅGOR OCH RESULTAT\n"
            f"{seen}\n\nBehöver du fler frågor? Svara med dem, annars en tom lista."
        )
    raw = llm.complete(prompt, user, json_mode=True)
    try:
        data = parse_json_object(raw)
    except LLMError:
        return {"queries": [], "cannot": None}
    specs = data.get("queries")
    if not isinstance(specs, list):
        specs = []
    cannot = data.get("cannot")
    return {
        "queries": [spec for spec in specs if isinstance(spec, dict)][:MAX_QUERIES],
        "cannot": str(cannot).strip() if cannot else None,
    }


def run_queries(
    table_data: dict[str, list[dict[str, Any]]],
    specs: list[dict[str, Any]],
    *,
    schema: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Kör frågorna. Ett fel blir ett resultat med feltext, inte ett avbrott."""
    results = []
    for spec in specs:
        try:
            result = query.run(table_data, spec, schema=schema)
        except query.QueryError as exc:
            results.append({"spec": spec, "error": str(exc)})
            continue
        results.append(
            {
                "spec": spec,
                "table": result["table"],
                "columns": result["columns"],
                "rows": result["rows"],
                "matched_rows": result["matched_rows"],
                "group_count": result["group_count"],
                "truncated": result["truncated"],
                "text": query.render(result),
            }
        )
    return results


def _results_text(results: list[dict[str, Any]]) -> str:
    blocks = []
    for i, result in enumerate(results, start=1):
        spec = json.dumps(result.get("spec") or {}, ensure_ascii=False)
        if result.get("error"):
            blocks.append(f"FRÅGA {i}: {spec}\nFEL: {result['error']}")
            continue
        blocks.append(f"FRÅGA {i}: {spec}\n{result.get('text', '')}")
    return "\n\n".join(blocks)


def ask(
    table_data: dict[str, list[dict[str, Any]]],
    digest: dict[str, Any],
    question: str,
    *,
    client: LLMClient | None = None,
    max_rounds: int = MAX_ROUNDS,
) -> dict[str, Any]:
    """Låt en LLM svara på en fråga genom att ställa frågor mot tabellerna."""
    return ask_tables(
        table_data,
        render_digest_text(digest),
        question,
        client=client,
        max_rounds=max_rounds,
    )


def ask_tables(
    table_data: dict[str, list[dict[str, Any]]],
    digest_text: str,
    question: str,
    *,
    schema: dict[str, Any] | None = None,
    plan_prompt: str = _PLAN_PROMPT,
    answer_prompt: str = _ANSWER_PROMPT,
    client: LLMClient | None = None,
    max_rounds: int = MAX_ROUNDS,
) -> dict[str, Any]:
    """Fråga-svar-kärnan, delad av analysflikarna.

    Den tar översikten och datamodellen som färdig text, så att en annan
    tabellsamling (t.ex. simuleringsraderna) kan använda samma flöde med egen
    överblick och egna promptar. Siffrorna räknas alltid här, aldrig av
    modellen.
    """
    question = (question or "").strip()
    if not question:
        raise ValueError("Frågan är tom")

    llm = client or _client()
    results: list[dict[str, Any]] = []
    cannot = None

    for round_no in range(max(1, max_rounds)):
        plan = plan_queries(
            digest_text,
            question,
            llm=llm,
            seen=_results_text(results) if results else "",
            prompt=plan_prompt,
        )
        cannot = plan.get("cannot") or cannot
        specs = plan.get("queries") or []
        if not specs:
            break
        batch = run_queries(table_data, specs, schema=schema)
        results.extend(batch)
        # En fråga som inte gick att köra (fel kolumnnamn, fel operator) är det
        # enda som är värt en omgång till: då får modellen se felet och rätta.
        if not any(result.get("error") for result in batch):
            break

    user = (
        f"DATAMODELL\n{digest_text}\n\n"
        f"RESULTAT AV FRÅGORNA\n{_results_text(results) or '(inga frågor kunde köras)'}\n\n"
        f"FRÅGA\n{question}"
    )
    raw = llm.complete(answer_prompt, user, json_mode=True)

    try:
        data = _unwrap_answer(parse_json_object(raw))
    except LLMError:
        return {
            "answer": raw,
            "chart": None,
            "followups": [],
            "cannot_answer": None,
            "queries": results,
            "usage": llm.last_usage,
        }

    followups = data.get("followups")
    if not isinstance(followups, list):
        followups = []
    followups = [str(f) for f in followups if str(f).strip()][:4]

    answer_cannot = data.get("cannot_answer")
    answer_cannot = str(answer_cannot).strip() if answer_cannot else ""
    return {
        "answer": str(data.get("answer") or "").strip(),
        "chart": _clean_chart(data.get("chart")),
        "followups": followups,
        "cannot_answer": answer_cannot or cannot or None,
        "queries": results,
        "usage": llm.last_usage,
    }


class AnalysisStore:
    """Håller de inlästa matchprotokollen, tabellerna och översikten.

    Protokollen grupperas per källfil, så att en enskild fil kan tas bort igen
    när användaren avmarkerar den. Tabellerna byggs om när materialet ändras.
    """

    def __init__(
        self,
        *,
        parse: Callable[[str], tuple[list[dict[str, Any]], int]] | None = None,
        build_tables: Callable[
            [dict[str, list[dict[str, Any]]]], dict[str, list[dict[str, Any]]]
        ]
        | None = None,
        digest_builder: Callable[[dict[str, list[dict[str, Any]]]], dict[str, Any]]
        | None = None,
        count_key: str = "games",
    ) -> None:
        self._count_key = count_key
        self._parse = parse or parse_jsonl_text
        self._build_tables = build_tables or tables_module.build_many
        self._build_digest = digest_builder or build_digest
        self._sources: dict[str, list[dict[str, Any]]] = {}
        self._skipped: dict[str, int] = {}
        self._tables: dict[str, list[dict[str, Any]]] | None = None
        self._digest: dict[str, Any] | None = None
        self.lock = threading.Lock()

    def add_text(self, name: str, text: str) -> int:
        """Läs in raderna i en JSONL-text under ``name``. Returnerar antalet."""
        records, skipped = self._parse(text)
        with self.lock:
            self._sources[name] = records
            self._skipped[name] = skipped
            self._invalidate()
        return len(records)

    def add_file(self, path: str | Path) -> int:
        p = Path(path)
        return self.add_text(p.name, p.read_text(encoding="utf-8"))

    def remove(self, name: str) -> bool:
        """Ta bort en inläst källa. Returnerar True om den fanns."""
        with self.lock:
            self._skipped.pop(name, None)
            found = self._sources.pop(name, None) is not None
            self._invalidate()
            return found

    def sources(self) -> list[str]:
        with self.lock:
            return list(self._sources)

    def clear(self) -> None:
        with self.lock:
            self._sources = {}
            self._skipped = {}
            self._invalidate()

    def snapshot(self) -> list[dict[str, Any]]:
        with self.lock:
            return [rec for records in self._sources.values() for rec in records]

    def records_for(self, name: str) -> list[dict[str, Any]]:
        """Protokollen från en inläst källa, i filens ordning. Tom lista om okänd.

        Hela protokollen med händelser hålls kvar per källa, så en detaljvy kan
        läsa en enskild match utan att läsa om filen från disk.
        """
        with self.lock:
            return list(self._sources.get(name, []))

    def tables(self) -> dict[str, list[dict[str, Any]]]:
        """Analystabellerna, byggda en gång per material."""
        with self.lock:
            if self._tables is None:
                self._tables = self._build_tables(self._sources)
            return self._tables

    def digest(self) -> dict[str, Any]:
        with self.lock:
            if self._digest is None:
                self._digest = self._build_digest(self._sources)
            return self._digest

    def info(self) -> dict[str, Any]:
        with self.lock:
            return {
                self._count_key: sum(len(v) for v in self._sources.values()),
                "sources": list(self._sources),
                "skipped": sum(self._skipped.values()),
            }

    def _invalidate(self) -> None:
        self._tables = None
        self._digest = None
