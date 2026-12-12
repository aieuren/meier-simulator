"""Begreppslistan ska vara kort, tvådelad och i ordning.

Listan finns för oss, inte för den som läser kompisdokumentet. Testerna håller
den vid liv: nya ord ska in, gamla ord ska flyttas till andra sektionen, och
ingen term får stå på båda ställena.
"""

import re
from pathlib import Path

import pytest

ROT = Path(__file__).resolve().parent.parent
DOC = ROT / "docs/begrepp.md"

_ALFABET = "abcdefghijklmnopqrstuvwxyzåäö"


def _nyckel(text: str) -> tuple[int, ...]:
    """Sorteringsnyckel med svensk ordning, å ä ö efter z."""
    text = text.lower()
    return tuple(_ALFABET.index(c) if c in _ALFABET else ord(c) for c in text)


def _celler(rad: str) -> list[str]:
    return [c.strip() for c in rad.strip().strip("|").split("|")]


def _sektion(rubrik: str) -> list[list[str]]:
    text = DOC.read_text(encoding="utf-8")
    start = text.index(rubrik) + len(rubrik)
    rest = text[start:]
    slut = rest.find("\n## ")
    if slut != -1:
        rest = rest[:slut]
    rader = [
        _celler(ln)
        for ln in rest.splitlines()
        if ln.startswith("|") and not set(ln) <= set("|-: ")
    ]
    return rader[1:]


def _term(rad: list[str]) -> str:
    """Termen utan kodnamn och utan förbehåll."""
    return re.split(r"\s*\(|,", rad[0])[0].strip()


@pytest.fixture(scope="module")
def anvands():
    return _sektion("## Ord vi använder")


@pytest.fixture(scope="module")
def undviks():
    return _sektion("## Ord vi inte använder")


def test_listan_har_sina_tre_avsnitt_i_ordning():
    text = DOC.read_text(encoding="utf-8")
    rubriker = [ln for ln in text.splitlines() if ln.startswith("## ")]
    assert rubriker == [
        "## Så underhålls listan",
        "## Ord vi använder",
        "## Ord vi inte använder",
    ], f"begreppslistan har andra avsnitt: {rubriker}"


def test_underhallsinstruktionerna_star_forst_och_sager_vad_som_galler():
    text = DOC.read_text(encoding="utf-8")
    start = text.index("## Så underhålls listan")
    slut = text.index("## Ord vi använder")
    punkter = [ln for ln in text[start:slut].splitlines() if ln.startswith("- ")]
    assert len(punkter) >= 5, "instruktionerna ska säga hur listan fylls på"
    texten = " ".join(punkter).lower()
    for ordet in ("två sektioner", "kort mening", "kodnamnet", "alfabetisk"):
        assert ordet in texten, f"instruktionerna saknar {ordet!r}"
    assert "samma ändring" in texten, (
        "instruktionerna ska säga att nya ord åker in i samma ändring som inför dem"
    )


def test_varje_term_ar_en_kort_mening(anvands):
    assert anvands, "första sektionen är tom"
    for rad in anvands:
        assert len(rad) == 2, f"raden ska ha term och mening: {rad}"
        term, mening = rad
        assert term, "termen saknas"
        assert mening.endswith("."), f"meningen ska vara en mening: {mening!r}"
        assert len(mening) <= 90, f"meningen är för lång ({len(mening)}): {mening!r}"


def test_termerna_ar_i_alfabetisk_ordning(anvands, undviks):
    for rader, namn in ((anvands, "används"), (undviks, "undviks")):
        nycklar = [_nyckel(_term(rad)) for rad in rader]
        assert nycklar == sorted(nycklar), (
            f"sektionen '{namn}' är inte i ordning: "
            f"{[rad[0] for rad in rader]}"
        )


def test_inga_dubbla_termer(anvands, undviks):
    sedda = [_term(rad).lower() for rad in anvands]
    assert len(sedda) == len(set(sedda)), "en term står två gånger"


def test_ett_ord_star_inte_i_bada_sektionerna(anvands, undviks):
    anvanda = {_term(rad).lower() for rad in anvands}
    for rad in undviks:
        for ordet in re.split(r",|\s+om\s+", rad[0]):
            ordet = ordet.strip().lower()
            if ordet and ordet in anvanda:
                raise AssertionError(
                    f"{ordet!r} står både som term och som förbjudet ord"
                )


def test_varje_forbjudet_ord_har_en_ersattning(undviks):
    assert undviks, "andra sektionen är tom"
    for rad in undviks:
        assert len(rad) == 2, f"raden ska ha ord och ersättning: {rad}"
        assert rad[1], f"{rad[0]!r} saknar ersättning"


# Ord som alltid betyder samma sak och därför kan vaktas maskinellt. ``läsa``,
# ``modell`` och ``titta`` har bokstavliga betydelser också (läsa en logg,
# leverantörens modellnamn, egna tärningar) och kräver omdöme i stället för en
# regel.
_FORBJUDNA = (
    r"blint",
    r"brus\w*",
    r"brytare\w*",
    r"hållare\w*",
    r"läsanrop\w*",
    r"läsförmåga\w*",
    r"läsare\w*",
    r"läsning\w*",
    r"lättläst\w*",
    r"persona\w*",
    r"personlighet\w*",
    r"runda\w*",
    r"språkmodell\w*",
    r"synmarginal\w*",
    r"utvärderingsläge\w*",
)


def test_orden_vi_lagt_bort_finns_inte_i_prosan():
    """Andra sektionen ska gälla i dokument, kod, gränssnitt och tester.

    Bara den här filen och de två filerna som förklarar regeln (AGENTS.md och
    begreppslistan) får skriva orden. Kodnamn i backticks är litterala och
    hoppas över, och sammansättningar som ``inläsning`` och ``webbläsaren``
    träffas inte eftersom mönstren kräver ordgräns framför.
    """
    filer = [ROT / "README.md"]
    filer += sorted((ROT / "docs").rglob("*.md"))
    filer += sorted(
        p
        for p in (ROT / "meier").rglob("*")
        if p.suffix in {".py", ".html", ".js", ".css"}
    )
    filer += sorted((ROT / "tests").glob("*.py"))
    kvar = []
    for path in filer:
        if path.name in {"begrepp.md", "test_begrepp.py"}:
            continue
        text = re.sub(r"`[^`\n]*`", " ", path.read_text(encoding="utf-8"))
        for mönster in _FORBJUDNA:
            for m in re.finditer(rf"\b{mönster}", text, re.I):
                rad = text.count("\n", 0, m.start()) + 1
                kvar.append(f"{path.relative_to(ROT)}:{rad}: {m.group(0)}")
    assert not kvar, (
        "ord vi lagt bort finns kvar, se docs/begrepp.md andra sektionen:\n"
        + "\n".join(kvar)
    )
