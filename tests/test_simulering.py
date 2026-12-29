"""Test för spelarsimuleringen: en rad per simulering, ny dragning i varje.

Simuleringen skiljer sig från matchserien på två punkter, och det är dem
testerna vaktar: profilerna dras om inför **varje** simulering, och det som
sparas är profilen med taktik plus nyckeltalen — inte matcherna. Bordet är
Axel och slumpspelarna om ingen väljer ett annat.
"""

from __future__ import annotations

import pytest

from meier import simulering, slump


def test_bordet_ar_axel_och_slumpspelarna():
    """Standardbordet är räkneregelspelaren och slumpspelarna."""
    assert simulering.bordet() == ["axel", "slump1", "slump2", "slump3", "slump4"]


def test_valt_bord_spelas_i_stallet_for_standardbordet():
    """Ett eget bord går före standardbordet, och raden namnger dem som spelade."""
    rows = list(
        simulering.kör_simuleringar(
            simuleringar=1, matcher=2, roller=["berit", "cecilia"]
        )
    )

    assert len(rows) == 1
    assert [s["roll"] for s in rows[0]["spelare"]] == ["berit", "cecilia"]
    assert [s["namn"] for s in rows[0]["spelare"]] == ["Berit", "Cecilia"]


def test_tomt_bord_faller_tillbaka_pa_standardbordet():
    """Utan val spelas standardbordet, så en körning utan val beter sig som förut."""
    rows = list(simulering.kör_simuleringar(simuleringar=1, matcher=1, roller=[]))

    assert [s["roll"] for s in rows[0]["spelare"]] == simulering.bordet()


def test_profilerna_dras_om_for_varje_simulering(monkeypatch):
    """Kärnan: varje simulering är en egen serie med egen dragning.

    Inom simuleringen ska dragningen gälla hela vägen, alltså ett anrop per
    simulering och inte ett per match.
    """
    dragningar = []
    riktig = slump.drag_profiler

    def räknande(keys, **kwargs):
        dragningar.append(list(keys))
        return riktig(keys, **kwargs)

    monkeypatch.setattr(slump, "drag_profiler", räknande)
    rows = list(simulering.kör_simuleringar(simuleringar=3, matcher=2))

    assert len(rows) == 3
    assert len(dragningar) == 3
    assert all(nycklar == simulering.bordet() for nycklar in dragningar)


def test_en_rad_per_simulering_med_profil_och_vinster():
    rows = list(simulering.kör_simuleringar(simuleringar=2, matcher=2))

    assert [r["simulering"] for r in rows] == [1, 2]
    for row in rows:
        assert row["typ"] == "simulering"
        assert row["matcher"] == 2
        assert row["liv"] == 3
        assert row["bortfall"] == 0

        namn = [s["namn"] for s in row["spelare"]]
        assert len(namn) == 5
        assert [s["roll"] for s in row["spelare"]] == simulering.bordet()
        for s in row["spelare"]:
            # Profilen: de fyra talen, förmågorna och taktikens namn.
            assert set(s["params"]) == set(slump.TAL) | {"förutseende"}
            assert all(
                0.0 <= v <= 1.0 for v in s["params"].values() if v is not None
            )
            assert s["taktik"]
            assert s["matcher"] == 2
            # Slumpspelarna är dragna, Axel är registrets fasta profil.
            assert s["slump"] is (s["roll"] != "axel")

        # Vinster är det viktigaste talet, och det får aldrig överstiga matcherna.
        assert 0 <= sum(s["vinster"] for s in row["spelare"]) <= 2
        assert row["flest_vinster"]["namn"] in namn


def test_varje_simulering_har_egen_profil():
    """Raden bär den profil som gällde i just den simuleringen.

    Draget är slumpat, så testet kräver inte att två simuleringar skiljer sig —
    bara att varje rad bär fyra dragna slumpspelare med taktik.
    """
    rows = list(simulering.kör_simuleringar(simuleringar=4, matcher=1))

    profiler = [
        [
            (s["roll"], tuple(sorted(s["params"].items())), s["taktik"])
            for s in row["spelare"]
            if s["slump"]
        ]
        for row in rows
    ]
    assert len(profiler) == 4
    assert all(len(p) == 4 for p in profiler)
    assert all(taktik for p in profiler for _, _, taktik in p)


def test_checka_in_ar_avstangd_utan_push(tmp_path, monkeypatch):
    """Nödbromsen MEIER_LOGS_PUSH=0 ska stänga av incheckningen på riktigt."""
    monkeypatch.setenv("MEIER_LOGS_PUSH", "0")
    fil = tmp_path / "simuleringar-2026-12-11-101500.jsonl"
    fil.write_text("{}\n", encoding="utf-8")

    status = simulering.checka_in(fil, antal=1, matcher=20)

    assert status == "Incheckning avstängd (MEIER_LOGS_PUSH=0)."


def test_filnamn_har_tidsstampel_i_utc():
    """Namnet bär tiden i UTC, som seriernas, så att det går att tolka."""
    namn = simulering.filnamn(1796936670.0)

    assert namn == "simuleringar-2026-12-10-210430.jsonl"
