"""Tester för frågespråket mot analystabellerna."""

from __future__ import annotations

import pytest

from meier import query


def _tables():
    """Ett litet men realistiskt material: tre matcher, två roller."""
    actions = []
    for game in (1, 2, 3):
        for player, action, lives, belief, steps in (
            ("A", "påstå", 3, None, 1),
            ("B", "skicka", 2, 0.3, 0),
            ("A", "syna", 1, 0.6, 0),
            ("B", "syna", 0, 0.2, 0),
        ):
            actions.append(
                {
                    "source": "s.jsonl",
                    "game": game,
                    "round": 1,
                    "seq": len(actions),
                    "round_seq": len(actions) % 4,
                    "player": player,
                    "role": player.lower(),
                    "action": action,
                    "claim": 65,
                    "claim_steps": steps,
                    "previous_claim": 64,
                    "shown": 64,
                    "dice_high": 6,
                    "dice_low": 4,
                    "claim_true": action != "påstå",
                    "bluff": action == "påstå",
                    "unseen": False,
                    "actor_lives": lives,
                    "active_players": 2,
                    "caller_loses": (action == "syna" and player == "B"),
                    "holder": None,
                    "belief": belief,
                    "best_action": action,
                    "best_value": 0.1,
                    "ev_syna": 0.05,
                    "ev_skicka": -0.1,
                    "ev_sla": None,
                    "ev_chosen": 0.05,
                    "noise_cost": 0.0,
                }
            )
    match = [
        {
            "source": "s.jsonl",
            "game": game,
            "failed": False,
            "mode": "policy",
            "rounds": 1,
            "players": 2,
            "lives_per_player": 3,
            "winner": "A" if game != 2 else "B",
            "winner_role": "a" if game != 2 else "b",
            "starter": "A",
            "starter_won": game != 2,
            "duration_s": 0.2,
            "claims": 3,
            "bluffs": 3,
            "calls": 6,
            "caller_wins": 3,
            "unseen": 0,
            "lives_lost": 9,
            "llm_calls": 0,
            "tokens": 0,
        }
        for game in (1, 2, 3)
    ]
    return {"action": actions, "match": match, "player_match": [], "round": [], "read": []}


def test_count_without_group_gives_one_row():
    result = query.run(_tables(), {"table": "action", "metrics": [{"fn": "count"}]})
    assert result["columns"] == ["count"]
    assert result["rows"] == [[12]]
    assert result["matched_rows"] == 12
    assert result["group_count"] == 1


def test_group_by_one_column():
    result = query.run(
        _tables(), {"table": "action", "group": ["action"], "metrics": [{"fn": "count"}]}
    )
    assert result["rows"] == [["påstå", 3], ["skicka", 3], ["syna", 6]]


def test_group_by_two_columns():
    result = query.run(
        _tables(),
        {
            "table": "action",
            "group": ["player", "action"],
            "metrics": [{"fn": "count"}],
        },
    )
    assert ["A", "syna", 3] in result["rows"]
    assert len(result["rows"]) == 4


def test_filters_and_share():
    result = query.run(
        _tables(),
        {
            "table": "action",
            "where": [{"col": "action", "op": "==", "value": "syna"}],
            "group": ["player"],
            "metrics": [{"fn": "count"}, {"fn": "share", "col": "caller_loses"}],
        },
    )
    assert result["rows"] == [["A", 3, 0.0], ["B", 3, 1.0]]
    assert result["matched_rows"] == 6


def test_filter_with_in_and_not_in():
    inside = query.run(
        _tables(),
        {
            "table": "action",
            "where": [{"col": "action", "op": "in", "value": ["syna", "skicka"]}],
            "metrics": [{"fn": "count"}],
        },
    )
    assert inside["rows"] == [[9]]
    outside = query.run(
        _tables(),
        {
            "table": "action",
            "where": [{"col": "action", "op": "not_in", "value": ["syna"]}],
            "metrics": [{"fn": "count"}],
        },
    )
    assert outside["rows"] == [[6]]


def test_filter_on_bool_matches_true_and_one():
    for value in (True, 1):
        result = query.run(
            _tables(),
            {
                "table": "action",
                "where": [{"col": "bluff", "op": "==", "value": value}],
                "metrics": [{"fn": "count"}],
            },
        )
        assert result["rows"] == [[3]], value


def test_share_with_value_counts_bool_as_true():
    result = query.run(
        _tables(),
        {
            "table": "action",
            "group": ["action"],
            "metrics": [{"fn": "share", "col": "bluff"}],
        },
    )
    by_action = {row[0]: row[1] for row in result["rows"]}
    assert by_action["påstå"] == 1.0
    assert by_action["syna"] == 0.0


def test_numeric_metrics():
    result = query.run(
        _tables(),
        {
            "table": "action",
            "group": ["player"],
            "metrics": [
                {"fn": "mean", "col": "actor_lives"},
                {"fn": "median", "col": "actor_lives"},
                {"fn": "min", "col": "actor_lives"},
                {"fn": "max", "col": "actor_lives"},
                {"fn": "std", "col": "actor_lives"},
                {"fn": "sum", "col": "actor_lives"},
            ],
        },
    )
    row = next(row for row in result["rows"] if row[0] == "A")
    # A:s liv vid sina sex beslut: 3, 1 upprepade tre gånger.
    assert row[1] == 2.0  # medel
    assert row[2] == 2.0  # median
    assert row[3] == 1  # min
    assert row[4] == 3  # max
    assert row[5] == 1.0  # standardavvikelse
    assert row[6] == 12  # summa


def test_nunique_counts_distinct_values():
    result = query.run(
        _tables(), {"table": "action", "metrics": [{"fn": "nunique", "col": "game"}]}
    )
    assert result["rows"] == [[3]]


def test_correlate_needs_two_columns():
    result = query.run(
        _tables(),
        {
            "table": "action",
            "where": [{"col": "action", "op": "==", "value": "syna"}],
            "metrics": [{"fn": "correlate", "col": "belief", "col2": "actor_lives"}],
        },
    )
    # Tron sjunker när livet är lågt i testdatan, alltså positivt samband.
    value = result["rows"][0][0]
    assert 0.9 < value <= 1.0


def test_order_and_limit():
    result = query.run(
        _tables(),
        {
            "table": "match",
            "group": ["game"],
            "metrics": [{"fn": "count"}],
            "order": {"by": "count", "dir": "desc"},
            "limit": 2,
        },
    )
    assert result["rows"] == [[1, 1], [2, 1]]
    assert result["truncated"] is True
    assert result["group_count"] == 3


def test_order_by_the_column_name_of_a_metric():
    """Modellen skriver ofta kolumnnamnet i stället för måttets namn."""
    result = query.run(
        _tables(),
        {
            "table": "match",
            "group": ["game"],
            "metrics": [{"fn": "mean", "col": "duration_s"}],
            "order": {"by": "duration_s", "dir": "asc"},
        },
    )
    assert result["rows"][0][0] == 1


def test_unknown_order_key_is_an_error():
    """En okänd sorteringsnyckel ska ge fel, inte tyst ignoreras."""
    with pytest.raises(query.QueryError) as exc:
        query.run(
            _tables(),
            {
                "table": "action",
                "group": ["action"],
                "metrics": [{"fn": "count"}],
                "order": {"by": "antal", "dir": "desc"},
            },
        )
    assert "count" in str(exc.value)


def test_missing_values_sort_last():
    """En grupp utan värde ska hamna sist, oavsett ordningens riktning."""
    spec = {
        "table": "action",
        "where": [{"col": "action", "op": "==", "value": "syna"}],
        "group": ["player"],
        "metrics": [{"fn": "mean", "col": "belief"}],
        "order": {"by": "mean_belief", "dir": "desc"},
    }
    result = query.run(_tables(), spec)
    assert [row[1] for row in result["rows"]] == [0.6, 0.2]

    tables = _tables()
    for row in tables["action"]:
        if row["player"] == "B" and row["action"] == "syna":
            row["belief"] = None
    result = query.run(tables, {**spec, "order": {"by": "mean_belief", "dir": "asc"}})
    assert result["rows"][-1] == ["B", None]


def test_unknown_table_lists_the_tables():
    with pytest.raises(query.QueryError) as exc:
        query.run(_tables(), {"table": "spelare"})
    assert "match" in str(exc.value) and "action" in str(exc.value)


def test_unknown_column_lists_the_columns():
    with pytest.raises(query.QueryError) as exc:
        query.run(_tables(), {"table": "action", "group": ["finns_inte"]})
    assert "finns_inte" in str(exc.value)
    assert "belief" in str(exc.value)


def test_unknown_operator_and_metric_are_rejected():
    with pytest.raises(query.QueryError):
        query.run(
            _tables(),
            {"table": "action", "where": [{"col": "action", "op": "~=", "value": 1}]},
        )
    with pytest.raises(query.QueryError):
        query.run(_tables(), {"table": "action", "metrics": [{"fn": "andel"}]})


def test_too_many_groups_is_rejected():
    with pytest.raises(query.QueryError):
        query.run(
            _tables(),
            {"table": "action", "group": ["player", "action", "round"], "metrics": [{"fn": "count"}]},
        )


def test_limit_is_capped():
    result = query.run(
        _tables(),
        {
            "table": "action",
            "group": ["seq"],
            "metrics": [{"fn": "count"}],
            "limit": 10_000,
        },
    )
    assert len(result["rows"]) <= query.MAX_LIMIT
    assert result["truncated"] is False


def test_render_is_readable():
    result = query.run(
        _tables(), {"table": "action", "group": ["action"], "metrics": [{"fn": "count"}]}
    )
    text = query.render(result)
    assert "action | count" in text
    assert "påstå | 3" in text
    assert "12 rader matchade" in text


# -- Intervall som gruppering ----------------------------------------------


def _tal_tabell(värden, *, kolumn="x"):
    """En tabell med en talkolumn, för intervallens kantfall."""
    schema = {"m": {"grain": "en rad per värde", "columns": [(kolumn, "float", "ett tal")]}}
    tabeller = {"m": [{kolumn: värde} for värde in värden]}
    return tabeller, schema


def test_group_by_interval_counts_each_bin():
    result = query.run(
        _tables(),
        {
            "table": "action",
            "group": [{"col": "belief", "bin": 0.1}],
            "metrics": [{"fn": "count"}],
        },
    )
    assert result["columns"] == ["belief_bin", "count"]
    # belief är 0,2, 0,3 och 0,6 (tre rader var) och tomt (tre). 0,6 är
    # kolumnens största värde och ligger på en kant, så det sluter det översta
    # intervallet i stället för att öppna ett tomt 0.6–0.7.
    assert result["rows"] == [
        ["0.2–0.3", 3],
        ["0.3–0.4", 3],
        ["0.5–0.6", 3],
        ["saknas", 3],
    ]


def test_interval_edges_are_not_moved_by_float_noise():
    # 0.3/0.1 blir 2.9999… i flyttal och får inte hamna i 0.2–0.3.
    tabeller, schema = _tal_tabell([0.0, 0.3, 0.7, 0.9])
    result = query.run(
        tabeller,
        {"table": "m", "group": [{"col": "x", "bin": 0.1}], "metrics": [{"fn": "count"}]},
        schema=schema,
    )
    assert [row[0] for row in result["rows"]] == ["0.0–0.1", "0.3–0.4", "0.7–0.8", "0.8–0.9"]


def test_the_top_interval_ends_at_the_largest_value():
    # Utan specialfallet hade 1,0 öppnat ett tomt 1.0–1.1 ovanför data.
    tabeller, schema = _tal_tabell([0.9, 1.0])
    result = query.run(
        tabeller,
        {"table": "m", "group": [{"col": "x", "bin": 0.1}], "metrics": [{"fn": "count"}]},
        schema=schema,
    )
    assert result["rows"] == [["0.9–1.0", 2]]


def test_interval_follows_the_width_decimals():
    tabeller, schema = _tal_tabell([0.05, 0.55])
    result = query.run(
        tabeller,
        {"table": "m", "group": [{"col": "x", "bin": 0.05}], "metrics": [{"fn": "count"}]},
        schema=schema,
    )
    assert result["rows"] == [["0.05–0.10", 1], ["0.50–0.55", 1]]


def test_interval_and_column_can_be_combined():
    result = query.run(
        _tables(),
        {
            "table": "action",
            "group": ["player", {"col": "belief", "bin": 0.1}],
            "metrics": [{"fn": "count"}],
        },
    )
    assert result["columns"] == ["player", "belief_bin", "count"]
    assert ["B", "0.2–0.3", 3] in result["rows"]


def test_interval_can_be_ordered_by_its_column_name():
    result = query.run(
        _tables(),
        {
            "table": "action",
            "group": [{"col": "belief", "bin": 0.1}],
            "metrics": [{"fn": "count"}],
            "order": {"by": "belief_bin", "dir": "desc"},
        },
    )
    assert [row[0] for row in result["rows"]][0] == "saknas"


def test_interval_without_a_width_is_rejected():
    with pytest.raises(query.QueryError, match="bin"):
        query.run(_tables(), {"table": "action", "group": [{"col": "belief"}]})


def test_interval_with_a_bad_width_is_rejected():
    with pytest.raises(query.QueryError, match="positivt tal"):
        query.run(
            _tables(), {"table": "action", "group": [{"col": "belief", "bin": 0}]}
        )


def test_interval_on_an_unknown_column_lists_the_columns():
    with pytest.raises(query.QueryError, match="finns inte"):
        query.run(
            _tables(), {"table": "action", "group": [{"col": "okänd", "bin": 0.1}]}
        )


def test_interval_on_text_values_is_rejected():
    with pytest.raises(query.QueryError, match="inte ett tal"):
        query.run(
            _tables(), {"table": "action", "group": [{"col": "player", "bin": 0.1}]}
        )


def test_interval_of_a_single_value_gives_one_row():
    tabeller, schema = _tal_tabell([0.42, 0.42])
    result = query.run(
        tabeller,
        {"table": "m", "group": [{"col": "x", "bin": 0.1}], "metrics": [{"fn": "count"}]},
        schema=schema,
    )
    assert result["rows"] == [["0.4–0.5", 2]]
