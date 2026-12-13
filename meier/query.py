"""Frågespråk mot analystabellerna.

Analysmodellen får datamodellen (:func:`meier.tables.render_schema`) och kan
ställa frågor i stället för att få en färdig sammanställning. En fråga är ett
litet JSON-objekt: vilken tabell, vilka rader (filter), hur de grupperas och
vilka mått som ska räknas. Allt körs här, deterministiskt och på hela
materialet – modellen räknar aldrig själv och kan därför inte hitta på siffror.

Ett filter är ``{"col": "action", "op": "==", "value": "syna"}``. Ett mått är
``{"fn": "mean", "col": "actor_lives"}``. Frågan kan grupperas på högst två
kolumner och ge högst :data:`MAX_LIMIT` rader.
"""

from __future__ import annotations

import math
from typing import Any

from .tables import TABLES

#: Operatorer i ett filter.
OPS = ("==", "!=", "<", "<=", ">", ">=", "in", "not_in")

#: Mått som går att räkna.
FNS = ("count", "share", "mean", "median", "sum", "min", "max", "std", "nunique", "correlate")

DEFAULT_LIMIT = 25
MAX_LIMIT = 200


class QueryError(ValueError):
    """Frågan går inte att köra. Meddelandet ska gå att rätta efter."""


def _columns(table: str, schema: dict[str, Any] | None = None) -> list[str]:
    return [name for name, _, _ in (schema or TABLES)[table]["columns"]]


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _as_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _match_condition(
    row: dict[str, Any],
    cond: dict[str, Any],
    table: str,
    schema: dict[str, Any] | None = None,
) -> bool:
    if not isinstance(cond, dict):
        raise QueryError(f"Filtervillkoren ska vara objekt, fick {cond!r}")
    column = cond.get("col")
    if column not in _columns(table, schema):
        raise QueryError(
            f"Kolumnen {column!r} finns inte i {table}. "
            f"Användbara: {', '.join(_columns(table, schema))}"
        )
    op = cond.get("op", "==")
    if op not in OPS:
        raise QueryError(f"Operatorn {op!r} stöds inte. Använd: {', '.join(OPS)}")
    value = cond.get("value")
    actual = row.get(column)
    if op == "in":
        return actual in (value or [])
    if op == "not_in":
        return actual not in (value or [])
    if actual is None:
        return False
    if isinstance(actual, bool):
        # Modellen skriver true/false, men JSON kan också ge 1/0.
        if isinstance(value, bool):
            return _compare(actual, value, op)
        if _as_number(value) is not None:
            return _compare(1.0 if actual else 0.0, _as_number(value), op)
        return False
    return _compare(actual, value, op)


def _compare(actual: Any, value: Any, op: str) -> bool:
    try:
        if op == "==":
            return actual == value
        if op == "!=":
            return actual != value
        if op == "<":
            return actual < value
        if op == "<=":
            return actual <= value
        if op == ">":
            return actual > value
        if op == ">=":
            return actual >= value
    except TypeError:
        return False
    raise QueryError(f"Operatorn {op!r} stöds inte")


def _numbers(rows: list[dict[str, Any]], column: str) -> list[float]:
    out = []
    for row in rows:
        value = _as_number(row.get(column))
        if value is not None:
            out.append(value)
    return out


def _pearson(rows: list[dict[str, Any]], a: str, b: str) -> float | None:
    pairs = [
        (x, y)
        for x, y in (
            (_as_number(row.get(a)), _as_number(row.get(b))) for row in rows
        )
        if x is not None and y is not None
    ]
    if len(pairs) < 3:
        return None
    n = len(pairs)
    mean_x = sum(x for x, _ in pairs) / n
    mean_y = sum(y for _, y in pairs) / n
    sx = math.sqrt(sum((x - mean_x) ** 2 for x, _ in pairs))
    sy = math.sqrt(sum((y - mean_y) ** 2 for _, y in pairs))
    if sx == 0 or sy == 0:
        return None
    cov = sum((x - mean_x) * (y - mean_y) for x, y in pairs)
    return round(cov / (sx * sy), 4)


def _metric(
    rows: list[dict[str, Any]],
    spec: dict[str, Any],
    table: str,
    schema: dict[str, Any] | None = None,
) -> tuple[str, Any]:
    """Räkna ett mått. Returnerar (kolumnnamn, värde)."""
    fn = spec.get("fn")
    if fn not in FNS:
        raise QueryError(f"Måttet {fn!r} stöds inte. Använd: {', '.join(FNS)}")
    column = spec.get("col")
    if fn == "count":
        return "count", len(rows)
    if fn == "correlate":
        other = spec.get("col2")
        for name in (column, other):
            if name not in _columns(table, schema):
                raise QueryError(
                    f"Kolumnen {name!r} finns inte i {table}. "
                    f"Användbara: {', '.join(_columns(table, schema))}"
                )
        return f"corr_{column}_{other}", _pearson(rows, column, other)
    if column not in _columns(table, schema):
        raise QueryError(
            f"Kolumnen {column!r} finns inte i {table}. "
            f"Användbara: {', '.join(_columns(table, schema))}"
        )
    if fn == "nunique":
        return f"nunique_{column}", len({row.get(column) for row in rows})
    values = _numbers(rows, column)
    if fn == "share":
        target = spec.get("value", True)
        if not values:
            return f"share_{column}", None
        hits = sum(1 for row in rows if _share_hit(row.get(column), target))
        return f"share_{column}", round(hits / len(rows), 4) if rows else None
    if not values:
        return f"{fn}_{column}", None
    if fn == "mean":
        return f"mean_{column}", round(sum(values) / len(values), 4)
    if fn == "sum":
        return f"sum_{column}", round(sum(values), 4)
    if fn == "min":
        return f"min_{column}", round(min(values), 4)
    if fn == "max":
        return f"max_{column}", round(max(values), 4)
    if fn == "std":
        mean = sum(values) / len(values)
        var = sum((v - mean) ** 2 for v in values) / len(values)
        return f"std_{column}", round(math.sqrt(var), 4)
    ordered = sorted(values)
    mid = len(ordered) // 2
    median = ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2
    return f"median_{column}", round(median, 4)


def _share_hit(actual: Any, target: Any) -> bool:
    if isinstance(actual, bool):
        if isinstance(target, bool):
            return actual is target
        number = _as_number(target)
        return number is not None and _as_number(actual) == number
    if isinstance(target, bool) and _is_number(actual):
        return bool(actual) is target
    return actual == target


def run(
    tables: dict[str, list[dict[str, Any]]],
    spec: dict[str, Any],
    *,
    schema: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Kör en fråga och returnera en tabell med kolumnnamn och rader.

    ``schema`` är datamodellen frågan gäller. Standard är matchtabellerna; en
    annan samling tabeller skickar in sin egen, så att frågespråket är detsamma
    överallt.
    """
    schema = schema or TABLES
    if not isinstance(spec, dict):
        raise QueryError("Frågan ska vara ett objekt")
    table = spec.get("table")
    if table not in schema:
        raise QueryError(
            f"Tabellen {table!r} finns inte. Användbara: {', '.join(schema)}"
        )
    rows = tables.get(table) or []
    for cond in spec.get("where") or []:
        rows = [row for row in rows if _match_condition(row, cond, table, schema)]

    group = spec.get("group") or []
    if isinstance(group, str):
        group = [group]
    if len(group) > 2:
        raise QueryError("Gruppera på högst två kolumner")
    for name in group:
        if name not in _columns(table, schema):
            raise QueryError(
                f"Kolumnen {name!r} finns inte i {table}. "
                f"Användbara: {', '.join(_columns(table, schema))}"
            )

    metrics = spec.get("metrics") or [{"fn": "count"}]
    if isinstance(metrics, dict):
        metrics = [metrics]

    grouped: dict[tuple, list[dict[str, Any]]] = {}
    if group:
        for row in rows:
            grouped.setdefault(tuple(row.get(name) for name in group), []).append(row)
    else:
        grouped[()] = rows

    named: list[tuple[str, Any]] = []
    out_rows = []
    for key, bucket in grouped.items():
        values: list[Any] = list(key)
        row = {name: value for name, value in zip(group, key)}
        for metric_spec in metrics:
            name, value = _metric(bucket, metric_spec, table, schema)
            named.append((name, value))
            row[name] = value
        out_rows.append(row)

    metric_names: list[str] = []
    for metric_spec in metrics:
        name, _ = _metric(rows[:1] if rows else [], metric_spec, table, schema)
        if name not in metric_names:
            metric_names.append(name)

    order = spec.get("order") or {}
    by = _order_key(order, metrics, metric_names, group) if isinstance(order, dict) else None
    if by is not None:
        reverse = str(order.get("dir", "desc")).lower() != "asc"
        # Tomma värden ska ligga sist oavsett riktning, så de sorteras för sig.
        missing = [row for row in out_rows if row.get(by) is None]
        present = [row for row in out_rows if row.get(by) is not None]
        try:
            present.sort(key=lambda row: row.get(by), reverse=reverse)
        except TypeError:
            present.sort(key=lambda row: str(row.get(by)), reverse=reverse)
        out_rows = present + missing

    limit = spec.get("limit", DEFAULT_LIMIT)
    if not isinstance(limit, int) or limit <= 0:
        limit = DEFAULT_LIMIT
    limit = min(limit, MAX_LIMIT)
    truncated = len(out_rows) > limit
    out_rows = out_rows[:limit]

    return {
        "table": table,
        "columns": list(group) + metric_names,
        "rows": [[row.get(name) for name in list(group) + metric_names] for row in out_rows],
        "matched_rows": len(rows),
        "group_count": len(grouped),
        "truncated": truncated,
        "spec": spec,
    }


def _order_key(order: dict, metrics: list, metric_names: list[str], group: list[str]) -> str | None:
    """Vilken kolumn sorteringen gäller.

    Modellen skriver ofta kolumnnamnet (``predictability_error``) i stället för
    måttets namn (``mean_predictability_error``). Det pekar otvetydigt ut ett
    mått, så det godtas. En nyckel som inte pekar ut något alls ger fel i
    stället för att tyst ignoreras – annars ser resultatet sorterat ut utan att
    vara det.
    """
    wanted = order.get("by")
    if not wanted:
        return None
    sortable = metric_names + list(group)
    if wanted in sortable:
        return wanted
    hits = [
        name
        for name, metric in zip(metric_names, metrics)
        if metric.get("col") == wanted or metric.get("col2") == wanted
    ]
    if len(hits) == 1:
        return hits[0]
    raise QueryError(
        f"Kan inte sortera på {wanted!r}. Giltiga nycklar: " + ", ".join(sortable)
    )


def render(result: dict[str, Any]) -> str:
    """Resultatet som text, för modellen och för loggen."""
    columns = result.get("columns") or []
    rows = result.get("rows") or []
    lines = [" | ".join(columns)]
    for row in rows:
        lines.append(" | ".join("" if value is None else str(value) for value in row))
    note = (
        f"({result.get('matched_rows', 0)} rader matchade, "
        f"{result.get('group_count', 0)} grupper"
        f"{', visar de första ' + str(len(rows)) if result.get('truncated') else ''})"
    )
    lines.append(note)
    return "\n".join(lines)
