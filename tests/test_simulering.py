"""Test för spelarsimuleringen: en rad per simulering, ny dragning i varje simulering.

Simuleringen skiljer sig från matchserien på två punkter, och det är dem
testerna vaktar: profilerna dras om inför **varje** simulering, och det som sparas är
profilen med taktik plus nyckeltalen — inte matcherna.
"""

from __future__ import annotations

import pytest

from meier import simulering, slump

SPELARE = ["axel", "slump1", "slump2"]


def test_profilerna_dras_om_for_varje_simulering(monkeypatch):
    """Kärnan: varje simulering är en egen serie med egen dragning.

    Inom simuleringen ska dragningen gälla hela vägen, alltså ett anrop per simulering och
    inte ett per match.
    """
    dragningar = []
    riktig = slump.drag_profiler

    def räknande(keys, **kwargs):
        dragningar.append(list(keys))
        return riktig(keys, **kwargs)

    monkeypatch.setattr(slump, "drag_profiler", räknande)
    rows = list(simulering.kör_simuleringar(SPELARE, simuleringar=3, matcher=2))

    assert len(rows) == 3
    assert len(dragningar) == 3
    assert all(nycklar == SPELARE for nycklar in dragningar)


def test_en_rad_per_simulering_med_profil_och_vinster():
    rows = list(simulering.kör_simuleringar(SPELARE, simuleringar=2, matcher=2))

    assert [r["simulering"] for r in rows] == [1, 2]
    for row in rows:
        assert row["typ"] == "simulering"
        assert row["matcher"] == 2
        assert row["liv"] == 3
        assert row["bortfall"] == 0

        namn = [s["namn"] for s in row["spelare"]]
        assert len(namn) == 3
        for s in row["spelare"]:
            # Profilen: de fyra talen och taktikens namn.
            assert set(s["params"]) == set(slump.TAL)
            assert all(0.0 <= v <= 1.0 for v in s["params"].values())
            assert s["taktik"]
            assert s["matcher"] == 2
            # Slumpspelarna är dragna, Axel är registrets fasta profil.
            assert s["slump"] is (s["roll"] != "axel")

        # Vinster är det viktigaste talet, och det får aldrig överstiga matcherna.
        assert 0 <= sum(s["vinster"] for s in row["spelare"]) <= 2
        assert row["flest_vinster"]["namn"] in namn


def test_profilen_kan_skilja_sig_mellan_simuleringarna():
    """Två simuleringar ska kunna få olika profiler. Draget är slumpat, så testet
    kräver bara att raderna är oberoende ifyllda — inte att de skiljer sig."""
    rows = list(simulering.kör_simuleringar(SPELARE, simuleringar=4, matcher=1))
    profiler = [
        tuple(
            (s["roll"], tuple(sorted(s["params"].items())), s["taktik"])
            for s in row["spelare"]
            if s["slump"]
        )
        for row in rows
    ]
    assert len(profiler) == 4
    assert all(len(p) == 2 for p in profiler)


def test_sammanstall_summerar_vinster():
    rows = [
        {
            "simulering": 1,
            "matcher": 2,
            "spelare": [
                {"roll": "axel", "namn": "Axel", "matcher": 2, "vinster": 1},
                {"roll": "slump1", "namn": "Slumpen 1", "matcher": 2, "vinster": 1},
            ],
        },
        {
            "simulering": 2,
            "matcher": 2,
            "spelare": [
                {"roll": "axel", "namn": "Axel", "matcher": 2, "vinster": 2},
                {"roll": "slump1", "namn": "Slumpen 1", "matcher": 2, "vinster": 0},
            ],
        },
    ]

    totals = simulering.sammanstall(rows)

    assert totals["simuleringar"] == 2
    assert totals["matcher"] == 4
    assert [s["namn"] for s in totals["spelare"]] == ["Axel", "Slumpen 1"]
    assert totals["spelare"][0]["vinster"] == 3
    assert totals["spelare"][0]["matcher"] == 4
    assert totals["spelare"][0]["vinst_andel"] == pytest.approx(0.75)


def test_sammanstall_utan_rader_ar_tom():
    assert simulering.sammanstall([]) == {
        "simuleringar": 0,
        "matcher": 0,
        "spelare": [],
    }


def test_filnamn_har_tidsstampel():
    namn = simulering.filnamn(1796936670.0)
    assert namn.startswith("simuleringar-")
    assert namn.endswith(".jsonl")
