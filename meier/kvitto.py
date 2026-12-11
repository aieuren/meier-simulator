"""Kvittot: vilka profiler som spelade, och hur det gick. Ren text.

Texten är till för att sparas. Den skrivs därför som en tabell i fast bredd, med
svenskt decimalkomma, och utan något som bara går att läsa i gränssnittet. Den
som vill spara en match eller en serie kopierar texten och klistrar in den i en
fil.

Kvittot svarar på två frågor som loggen inte svarar på av sig själv: **vilken
profil** spelaren hade (fyra tal och taktiken vid namn), och **hur det gick**
(vinster, synar, bluffar). För en slumpspelare är det första värdet det enda
stället där den dragna profilen står kvar efter matchen.
"""

from __future__ import annotations

from typing import Any

#: Kolumnrubriker för profilen, i den ordning talen skrivs ut.
PROFIL_KOLUMNER = ("Förs.", "Stat.", "Oför.", "Bed.")


def tal(value: Any) -> str:
    """Ett tal med två decimaler och komma, eller streck om det saknas."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return "–"
    return f"{float(value):.2f}".replace(".", ",")


def andel(value: Any) -> str:
    """En andel som procent med heltal, eller streck om den saknas."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return "–"
    return f"{100 * float(value):.0f} %"


def tabell(rubriker: list[str], rader: list[list[str]]) -> str:
    """En tabell i fast bredd, vänsterställd, med två mellanslag mellan kolumnerna."""
    bredder = [
        max([len(rubriker[i])] + [len(rad[i]) for rad in rader])
        for i in range(len(rubriker))
    ]
    linjer = [
        "  ".join(cell.ljust(bredder[i]) for i, cell in enumerate(rubriker)).rstrip()
    ]
    linjer.append("  ".join("–" * b for b in bredder))
    for rad in rader:
        linjer.append(
            "  ".join(cell.ljust(bredder[i]) for i, cell in enumerate(rad)).rstrip()
        )
    return "\n".join(linjer)


def _profil_rader(spelare: list[dict[str, Any]]) -> list[list[str]]:
    """De fyra talen och taktikens namn, som fyra kolumner plus en."""
    rader = []
    for s in spelare:
        params = s.get("params") or {}
        rader.append(
            [
                s["namn"],
                tal(params.get("caution")),
                tal(params.get("statistics_trust")),
                tal(params.get("unpredictability")),
                tal(params.get("opponent_profiling")),
                s.get("taktik") or "–",
            ]
        )
    return rader


def _när(sekunder: Any) -> str:
    """Tidpunkten som lokal tid, eller streck."""
    if not isinstance(sekunder, (int, float)):
        return "–"
    from datetime import datetime

    return datetime.fromtimestamp(float(sekunder)).strftime("%Y-%m-%d %H:%M")


def _huvud(titel: str, delar: list[str]) -> str:
    return f"{titel}\n{' · '.join(delar)}\n\n"


def _dragen(spelare: list[dict[str, Any]], nar: str) -> list[str]:
    """En rad om att profiler drogs, när någon av spelarna är en slumpspelare."""
    if not any(s.get("slump") for s in spelare):
        return []
    namn = ", ".join(s["namn"] for s in spelare if s.get("slump"))
    return ["", "", f"Profilerna drogs {nar}: {namn}."]


def en_match(
    *,
    spelare: list[dict[str, Any]],
    stats: dict[str, dict[str, Any]],
    liv: dict[str, int],
    vinnare: str | None,
    omgångar: int,
    när: Any,
    liv_start: int = 3,
    meier_varv: int = 0,
) -> str:
    """Kvitto för en match: profilen och hur det gick för varje spelare."""
    rader = []
    for s, profil_rad in zip(spelare, _profil_rader(spelare)):
        namn = s["namn"]
        st = stats.get(namn) or {}
        rader.append(
            profil_rad
            + [
                str(liv.get(namn, "–")),
                str(st.get("claims", 0)),
                str(st.get("bluffs", 0)),
                str(st.get("calls", 0)),
                str(st.get("calls_won", 0)),
                str(st.get("calls_lost", 0)),
            ]
        )
    text = _huvud(
        "MEIER – EN MATCH",
        [
            _när(när),
            f"{len(spelare)} spelare",
            f"{liv_start} liv",
            f"{omgångar} omgångar",
            f"vinnare: {vinnare or 'ingen'}",
        ],
    )
    text += tabell(
        ["Spelare", *PROFIL_KOLUMNER, "Taktik"]
        + ["Liv", "Påst.", "Bluff", "Syn", "Rätt", "Fel"],
        rader,
    )
    if meier_varv:
        text += f"\n\nMeier-varv utan syn: {meier_varv}."
    text += "\n".join(_dragen(spelare, "för den här matchen"))
    return text + "\n"


def en_serie(
    *,
    spelare: list[dict[str, Any]],
    resultat: dict[str, dict[str, Any]],
    matcher: int,
    från: Any,
    till: Any,
    liv: int = 3,
    avbrutna: int = 0,
) -> str:
    """Kvitto för en serie: profilen som gällde, och hur det gick i serien.

    ``spelare`` bär de värden som gällde. Har profilen ändrats under serien står
    det i raden om dragningen, för då är siffrorna ett medelvärde över flera
    profiler och inte en egenskap hos en.
    """
    rader = []
    for s, profil_rad in zip(spelare, _profil_rader(spelare)):
        b = resultat.get(s.get("roll")) or {}
        rader.append(
            profil_rad
            + [
                str(b.get("games", 0)),
                str(b.get("wins", 0)),
                andel(b.get("win_rate")),
                andel(b.get("bluff_rate")),
                andel(b.get("call_rate")),
                andel(b.get("call_success_rate")),
            ]
        )
    delar = [
        f"{_när(från)} → {_när(till)}",
        f"{matcher} matcher",
        f"{len(spelare)} spelare",
        f"{liv} liv",
    ]
    if avbrutna:
        delar.append(f"{avbrutna} avbrutna")
    text = _huvud("MEIER – MATCHSERIE", delar)
    text += tabell(
        ["Spelare", *PROFIL_KOLUMNER, "Taktik"]
        + ["Matcher", "Vinster", "Vinst%", "Bluff%", "Syn%", "Syn rätt%"],
        rader,
    )
    vinnare = sorted(
        ((s["namn"], (resultat.get(s.get("roll")) or {}).get("wins", 0)) for s in spelare),
        key=lambda par: -par[1],
    )
    if vinnare and vinnare[0][1] > 0:
        text += f"\n\nFlest vinster: {vinnare[0][0]}, {vinnare[0][1]} av {matcher}."
    text += "\n".join(
        _dragen(spelare, "vid seriens början och gällde hela serien")
    )
    return text + "\n"


def av_protokoll(rec: dict[str, Any]) -> str:
    """Kvitto för en match, ur en post i loggen."""
    if rec.get("failed"):
        return (
            "MEIER – EN MATCH\n"
            f"{_när(rec.get('finished_at'))} · matchen föll bort\n\n"
            f"{rec.get('error') or 'okänt fel'}\n"
        )
    spelare = [
        {
            "namn": p.get("name"),
            "params": p.get("params") or {},
            "taktik": p.get("taktik"),
            "slump": p.get("slump", False),
        }
        for p in rec.get("players") or []
    ]
    omgångar_utan_syn = sum(
        1 for rad in rec.get("round_rows") or [] if rad.get("ended_by") == "meier_varv"
    )
    return en_match(
        spelare=spelare,
        stats=rec.get("player_stats") or {},
        liv=rec.get("lives") or {},
        vinnare=rec.get("winner"),
        omgångar=int(rec.get("rounds") or 0),
        när=rec.get("finished_at"),
        liv_start=int(rec.get("lives_per_player") or 3),
        meier_varv=omgångar_utan_syn,
    )


def av_serie(
    records: list[dict[str, Any]],
    summary: dict[str, Any] | None = None,
    *,
    count: int | None = None,
    från: Any = None,
    till: Any = None,
) -> str:
    """Kvitto för en serie, ur posterna i loggen.

    Profilerna läses ur den första spelade matchen. Avviker en senare match
    skrivs det ut, i stället för att kvittot påstår en profil som inte gällde.
    """
    from .match import summarize

    spelade = [rec for rec in records if not rec.get("failed")]
    if not spelade:
        return "MEIER – MATCHSERIE\nInga spelade matcher.\n"
    summary = summary or summarize(records)
    första = spelade[0]
    spelare = [
        {
            "namn": p.get("name"),
            "roll": p.get("role"),
            "params": p.get("params") or {},
            "taktik": p.get("taktik"),
            "slump": p.get("slump", False),
        }
        for p in första.get("players") or []
    ]
    # Samma roll med olika tal eller taktik i serien: säg det, tiga inte.
    varierar = []
    for s in spelare:
        varianter = {
            (
                tuple(sorted((k, round(float(v), 3)) for k, v in (p.get("params") or {}).items())),
                p.get("taktik"),
            )
            for rec in spelade
            for p in rec.get("players") or []
            if p.get("role") == s["roll"]
        }
        if len(varianter) > 1:
            varierar.append(s["namn"])
    text = en_serie(
        spelare=spelare,
        resultat=summary.get("roles") or {},
        matcher=count or len(records),
        från=från if från is not None else första.get("finished_at"),
        till=till if till is not None else spelade[-1].get("finished_at"),
        liv=int(första.get("lives_per_player") or 3),
        avbrutna=int((summary.get("aborted") or {}).get("count", 0)),
    )
    if varierar:
        text += (
            "\nOBS: profilen ändrades under serien för "
            + ", ".join(varierar)
            + ". Siffrorna gäller blandade profiler.\n"
        )
    return text
