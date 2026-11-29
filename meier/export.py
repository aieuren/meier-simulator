"""Exportera inlästa matchprotokoll till analystabeller.

Körs som kommando när materialet ska analyseras i ett riktigt verktyg i stället
för i appen::

    python -m meier.export meier-logs/*.jsonl --sqlite meier-logs.sqlite

Tabellerna skrivs med samma schema som appens analys använder
(:mod:`meier.tables`), så en fråga som fungerar här fungerar där.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

from . import analysis, protocol, tables


def load(paths: list[str]) -> dict[str, list[dict]]:
    """Läs protokollen per fil. Filnamnet blir källans namn i tabellerna."""
    sources: dict[str, list[dict]] = {}
    for path in paths:
        p = Path(path)
        records, skipped = analysis.parse_jsonl_text(p.read_text(encoding="utf-8"))
        if skipped:
            print(f"{p.name}: hoppade över {skipped} rader (annan protokollversion)")
        if records:
            sources[p.name] = records
    return sources


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="meier.export",
        description="Vik ut matchprotokoll (JSONL) till analystabeller.",
    )
    parser.add_argument("paths", nargs="+", help="JSONL-filer med matchprotokoll")
    parser.add_argument(
        "--sqlite", metavar="FIL", help="skriv tabellerna till en SQLite-fil"
    )
    parser.add_argument(
        "--csv", metavar="KATALOG", help="skriv en CSV-fil per tabell i katalogen"
    )
    args = parser.parse_args(argv)

    sources = load(args.paths)
    if not sources:
        print(f"Inga protokoll i version {protocol.VERSION} hittades.")
        return 1
    data = tables.build_many(sources)
    for name, rows in data.items():
        print(f"{name}: {len(rows)} rader")

    if args.sqlite:
        target = tables.write_sqlite(data, args.sqlite)
        print(f"SQLite: {target}")

    if args.csv:
        directory = Path(args.csv)
        directory.mkdir(parents=True, exist_ok=True)
        for name, spec in tables.TABLES.items():
            columns = [column for column, _, _ in spec["columns"]]
            path = directory / f"{name}.csv"
            with open(path, "w", encoding="utf-8", newline="") as fh:
                writer = csv.writer(fh)
                writer.writerow(columns)
                for row in data.get(name) or []:
                    writer.writerow([row.get(column) for column in columns])
        print(f"CSV: {directory}")
    return 0


if __name__ == "__main__":  # pragma: no cover - kommandoradsingång
    raise SystemExit(main())
