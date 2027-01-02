"""Låset på ``docs/spelaren.md``: tabellerna ska visa vad koden gör.

Filen är skriven för en människa och bär tio tabeller och ett antal trösklar.
Ingen av dem räknades om av någon test, till skillnad från grannfilerna, så
siffrorna kunde glida tyst. Proven här räknar om tabellerna ur ``Tal``,
``AgentParams``, ``CALL_ODDS`` och ``BasePolicy``, i samma form som
``test_axel_section_tables_match_the_policy`` i ``test_docs.py``.

Glider de isär är det dokumentet som är fel, inte koden. Byts ett tal i koden
med flit ska texten ändras medvetet, inte tyst.

Två tabeller kan inte räknas om ur en enda kodväg: trösklarna för
motståndarprofilering och statistiktilltro. ``belief`` har ett tal, och
profileringen sitter i bedömaren, så tabellerna är skolboksexempel på hur de två
skulle kunna samverka. De låses därför bara i det som koden garanterar: att
bilden faller bort vid ``statistics_trust = 1``, och att tärningarna gäller när
ingen motståndare ges. Se ``docs/att-gora.md``.
"""

import random
import re
from collections import Counter
from dataclasses import replace
from pathlib import Path

from meier import policy, rules
from meier.policy import CALL_ODDS, AgentParams, BasePolicy, Tal
from meier.taktik import ANTAGANDEN, BETEENDE, PROFIL_FÖRMÅGOR, PROFIL_NYCKLAR

SPELAREN = Path(__file__).resolve().parent.parent / "docs" / "spelaren.md"


# -- inläsning av filen -------------------------------------------------------


def _text() -> str:
    return SPELAREN.read_text(encoding="utf-8")


def _celler(rad: str) -> list[str]:
    return [c.strip() for c in rad.strip().strip("|").split("|")]


def _tabell(rubrik: str) -> list[list[str]]:
    """Tabellraderna under rubriken, utan rubrik- och avdelningsraden."""
    text = _text()
    start = text.index(rubrik)
    rest = text[start + len(rubrik):]
    slut = re.search(r"\n#{2,3} ", rest)
    stycke = rest[: slut.start()] if slut else rest
    rader = [_celler(rad) for rad in stycke.splitlines() if rad.startswith("|")]
    assert rader, f"hittar ingen tabell under {rubrik!r}"
    kropp = [
        rad
        for rad in rader[1:]
        if not all(re.fullmatch(r":?-{2,}:?", cell) for cell in rad)
    ]
    assert kropp, f"tabellen under {rubrik!r} har inga rader"
    return kropp


def _tal(cell: str) -> float:
    """Svensk decimal och minustecken, som i dokumentet."""
    rent = cell.replace("−", "-").replace("–", "-").replace(",", ".")
    rent = rent.replace("%", "").strip()
    return float(rent)


def _procent(cell: str) -> int:
    return int(round(_tal(cell)))


def _andel(cell: str) -> float:
    """0,3 → 0.3, men 30 % räknas inte hit."""
    return _tal(cell)


# -- koden som tabellerna påstår något om -------------------------------------


def _policy(**val) -> BasePolicy:
    """Standardtaktiken med de tal och profilvärden testet varierar."""
    params = {k: v for k, v in val.items() if k in AgentParams.__dataclass_fields__}
    tal = {k: v for k, v in val.items() if k in Tal.__dataclass_fields__}
    # Tabellerna är räknade utan marginal: slumpen hör till exemplet om marginalen.
    params.setdefault("unpredictability", 0.0)
    return BasePolicy(
        params=AgentParams(**params),
        tal=replace(Tal(), **tal),
        rng=random.Random(7),
        bluffkliv=val.get("bluffkliv", "minsta"),
    )


def _svar(cell: str) -> str:
    """Dokumentets verb blir kodens handlingsnamn."""
    ord = cell.strip()
    return {"synar": "syna", "skickar vidare": "skicka", "slår": "slå"}[ord]


def _synar_från(p: BasePolicy, **kw) -> int:
    """Det lägsta påståendet som spelaren synar, alltså tröskeln i tabellen."""
    synar = [c for c in rules.RANKING if p.decide_response(c, **kw).action == "syna"]
    assert synar, "spelaren synar ingenting alls"
    return max(synar, key=rules.RANKING.index)


def _synvärde(claim: int, q: float, annans_liv: float = 0.5, inertia: float = 0.0) -> float:
    """Tabellernas "Syna är värt": synens EV plus försprånget, som vägs i valet."""
    return CALL_ODDS[claim].ev_call(q, annans_liv) + inertia


# -- innehållsförteckningen ---------------------------------------------------


def _ankare(rubrik: str) -> str:
    """GitHubs ankarnamn: små bokstäver, skiljetecken bort, mellanslag blir bindestreck."""
    rent = rubrik.strip().lower()
    rent = re.sub(r"[^\w\såäö-]", "", rent)
    return rent.replace(" ", "-")


def test_innehallsforteckningen_pekar_på_rubriker_som_finns():
    """Varje länk i Innehåll ska träffa en rubrik som finns i filen."""
    text = _text()
    innehåll = text[text.index("## Innehåll") : text.index("## Profil och speltaktik")]
    rubriker: set[str] = set()
    sedda: dict[str, int] = {}
    for rad in text.splitlines():
        if not rad.startswith("#"):
            continue
        grund = _ankare(rad.lstrip("#"))
        antal = sedda.get(grund, 0)
        sedda[grund] = antal + 1
        # GitHub döper om den andra rubriken med samma namn till namn-1.
        rubriker.add(grund if antal == 0 else f"{grund}-{antal}")
    länkar = re.findall(r"\]\(#([^)]+)\)", innehåll)
    assert länkar, "Innehåll har inga länkar"
    saknade = [länk for länk in länkar if länk not in rubriker]
    assert not saknade, f"Innehåll länkar till rubriker som inte finns: {saknade}"


# -- tabellerna ---------------------------------------------------------------


def test_forsiktigheten_styr_synens_forsprang():
    """Två spelare med samma taktik synar olika högt, beroende på försiktigheten."""
    text = _text()
    rader = _tabell("### Beteende-attribut: synförsprång")
    for försiktighet, försprång, tröskel in rader:
        p = _policy(caution=_andel(försiktighet), synförsprång=0.3)
        assert round(p.inertia(), 2) == _tal(försprång), (
            f"försiktighet {försiktighet}: försprånget blir {p.inertia():.2f}"
        )
        assert rules.name(_synar_från(p)) == tröskel.strip(), (
            f"försiktighet {försiktighet}: koden synar från {rules.name(_synar_från(p))}"
        )

    # "Helt utan försprång skulle de syna först från 63."
    utan = _policy(caution=0.5, synförsprång=0.0)
    assert rules.name(_synar_från(utan)) == "63"
    assert "syna först från 63" in " ".join(text.split())

    # Försiktighetsavsnittets eget exempel: orädd från 61, försiktig från 63.
    orädd = _policy(caution=0.0, synförsprång=0.3)
    försiktig = _policy(caution=1.0, synförsprång=0.3)
    assert rules.name(_synar_från(orädd)) == "61"
    assert rules.name(_synar_från(försiktig)) == "63"


def test_vardet_av_annans_liv_flyttar_troskeln():
    """Exemplet under Värdet av annans liv: 0,5 ger 62, 1,0 ger 61."""
    text = " ".join(_text().split())
    assert "höjningar från 62 och uppåt" in text
    assert "syna redan från till exempel 61" in text

    halvt = _policy(annans_liv_vikt=0.5)
    helt = _policy(annans_liv_vikt=1.0)
    assert rules.name(_synar_från(halvt)) == "62"
    assert rules.name(_synar_från(helt)) == "61"


def test_slumpmarginalen_ger_fordelningen_i_tabellen():
    """Slumpmarginalen avgör bara när två svar är nästan lika bra — som vid 62."""
    rader = _tabell("### Beteende-attribut: Slumpmarginal för spelvärde")

    def fördelning(oförutsägbarhet: float, claim: int = 62) -> dict[str, int]:
        p = _policy(unpredictability=oförutsägbarhet, svaj_i_spelvärde=0.3)
        drag = Counter(p.decide_response(claim).action for _ in range(20000))
        ut = {namn: round(100 * drag[namn] / 20000) for namn in ("syna", "skicka", "slå")}
        # "aldrig" är noll, men texten skiljer inte på 0 % och aldrig.
        return {namn: (0 if antal == 0 else antal) for namn, antal in ut.items()}

    ordning = ("syna", "skicka", "slå")
    for rad in rader:
        oförutsägbarhet = _andel(rad[0])
        väntat = []
        for cell in rad[1:]:
            if cell.strip() == "aldrig":
                väntat.append(0)
            elif cell.strip() == "alltid":
                väntat.append(100)
            else:
                väntat.append(_procent(cell))
        beräknat = [fördelning(oförutsägbarhet)[namn] for namn in ordning]
        for namn, väntat_antal, antal in zip(ordning, väntat, beräknat):
            assert abs(antal - väntat_antal) <= 2, (
                f"oförutsägbarhet {rad[0]}, {namn}: tabellen säger {väntat_antal} %, "
                f"koden ger {antal} %"
            )

    # "Vid 66 är synen klart bäst, och då synar alla tre varje gång."
    for oförutsägbarhet in (0.0, 0.2, 0.5):
        p = _policy(unpredictability=oförutsägbarhet, svaj_i_spelvärde=0.3)
        assert {p.decide_response(66).action for _ in range(200)} == {"syna"}
    assert "Vid 66 är synen klart bäst" in _text()


def test_avsta_titt_tabellen_ar_forutsagbarheten_ganger_andelen():
    """Chansen att avstå är oförutsägbarheten gånger avstå_titt_andel."""
    rader = _tabell("### Beteende-attribut: avstå_titt_andel")
    förväntat = {"0": 0.0, "0,2": 0.10, "0,5": 0.25}
    for rad in rader:
        p = _policy(unpredictability=_andel(rad[0]), avstå_titt_andel=0.5)
        antal = sum(p.avstår_titten() for _ in range(20000))
        andel = antal / 20000
        assert abs(andel - förväntat[rad[0].strip()]) <= 0.015, (
            f"oförutsägbarhet {rad[0]}: koden avstår {andel:.3f}, tabellen säger {rad[1]}"
        )
    text = " ".join(_text().split())
    assert "1 gång av 10" in text and "1 gång av 4" in text


def test_bluffklivsexemplet_ger_fordelningen_i_tabellen():
    """Med tärning ska bluffen se ut som en ärlig höjning, alltså som tärningarna."""
    text = " ".join(_text().split())
    assert "62 (10 %), 63–65 (47 %), ett par (37 %) eller Meier (6 %)" in text

    p = _policy(bluffkliv="tärning")
    drag = Counter(p.decide_claim(43, previous_claim=61).claim for _ in range(20000))
    par = {11, 22, 33, 44, 55, 66}

    def andel(celler: set[int]) -> int:
        return round(100 * sum(drag[c] for c in celler) / 20000)

    assert abs(andel({62}) - 10) <= 2
    assert abs(andel({63, 64, 65}) - 47) <= 2
    assert abs(andel(par) - 37) <= 2
    assert abs(andel({rules.MEIER}) - 6) <= 2

    # "minsta" är den billigaste lögnen, alltså alltid ett steg.
    assert "Med minsta tar hen alltid minsta möjliga steg" in " ".join(_text().split())
    minst = _policy(bluffkliv="minsta")
    for _ in range(200):
        assert minst.decide_claim(43, previous_claim=61).claim == 62


def test_klivvikten_tabellen_foljer_kurvan():
    """Klivet flyttar tron, och tabellens tre rader är tre klivstorlekar."""
    rader = _tabell("### Beteende-attribut: klivvikt")
    p = _policy(klivvikt=0.3, kliv_ett=0.8, kliv_mellan=0.5, kliv_stort=0.2)
    for från, steg, tro, svar in rader:
        kliv = int(_tal(steg))
        q = p.belief(63, kliv=kliv)
        assert round(100 * q) == _procent(tro), (
            f"kliv {kliv} från {från}: koden tror {100 * q:.0f} %, tabellen {tro}"
        )
        beslut = p.decide_response(63, kliv=kliv)
        assert beslut.action == _svar(svar), f"kliv {kliv}: koden väljer {beslut.action}"

    # "Med klivvikt=0 tror spelaren 58 % oavsett höjningens storlek."
    utan = _policy(klivvikt=0.0)
    assert round(100 * utan.belief(63)) == 58
    assert "tror spelaren 58 %" in " ".join(_text().split())


def test_synrisktabellen_visar_vad_skicka_och_syna_ar_värda():
    """Två justeringar, samma påstående: värdet av att skicka flyttar sig, inte synens."""
    rader = _tabell("### Antagande: Justering av risken att bli synad")
    for justering, skicka, syna, svar in rader:
        p = _policy(synrisk_justering=_andel(justering))
        q = p.belief(62)
        assert round(p._hold_value(62, q), 2) == _tal(skicka), (
            f"justering {justering}: skicka är värt {p._hold_value(62, q):.2f}"
        )
        assert round(_synvärde(62, q, inertia=p.inertia()), 2) == _tal(syna), (
            f"justering {justering}: syna är värt {_synvärde(62, q, inertia=p.inertia()):.2f}"
        )
        assert p.decide_response(62).action == _svar(svar)


def test_bluffoppningstabellen_visar_oppningens_tro():
    """En öppning kan vara frivilligt falsk, så tärningarna säger inget om den."""
    rader = _tabell("### Antagande: bluff_oppning")
    for andel, skicka, syna, svar in rader:
        p = _policy(bluff_oppning=_andel(andel))
        q = p.belief(66, situation=policy.OPENING)
        assert round(q, 2) == _andel(andel), "tron på en öppning ska vara talet självt"
        assert round(p._hold_value(66, q), 2) == _tal(skicka), (
            f"bluff_oppning {andel}: skicka är värt {p._hold_value(66, q):.2f}"
        )
        assert round(_synvärde(66, q, inertia=p.inertia()), 2) == _tal(syna), (
            f"bluff_oppning {andel}: syna är värt {_synvärde(66, q, inertia=p.inertia()):.2f}"
        )
        assert p.decide_response(66, situation=policy.OPENING).action == _svar(svar)


def test_fortseendetabellen_visar_platsen_sist_i_varvet():
    """Nästa spelare är den som tittat — då är passet dyrt."""
    rader = _tabell("### Profil-värde: förutseende")
    for förutseende, värde, svar in rader:
        p = _policy(förutseende=_andel(förutseende))
        q = p.belief(54)
        beräknat = p._hold_value(54, q, svar_kvar=1, tittade=True)
        assert round(beräknat, 2) == _tal(värde), (
            f"förutseende {förutseende}: skicka är värt {beräknat:.2f}"
        )
        beslut = p.decide_response(54, svar_kvar=1, tittade=True)
        assert beslut.action == _svar(svar), (
            f"förutseende {förutseende}: koden väljer {beslut.action}"
        )


def test_minnestabellen_ar_rakneexempel_som_stammer():
    """Fönstret klipper bort det gamla: 3 bluffar av 20, sedan 8 av 10."""
    text = " ".join(_text().split())
    assert "11 bluffar av 30 (37 %)" in text
    assert "8 bluffar av 10 (80 %)" in text
    assert 3 + 8 == 11
    assert round(100 * 11 / 30) == 37
    assert 100 * 8 / 10 == 80


def test_bilden_faller_bort_nar_statistiktilltron_ar_ett():
    """Dokumentets två bildtabeller bygger på samma axel. Det koden garanterar:

    ``statistics_trust = 1`` ger tärningarna, oavsett vad spelaren tror om
    motståndaren, och utan en motståndare är tron alltid tärningarnas.
    """
    for trust in (1.0,):
        p = _policy(statistics_trust=trust)
        for claim in rules.RANKING:
            assert p.belief(claim, 0.0) == p.belief(claim), (
                f"med statistiktilltro {trust} ska bilden inte flytta tron på {rules.name(claim)}"
            )
    vanlig = _policy()
    for claim in rules.RANKING:
        assert vanlig.belief(claim) == CALL_ODDS[claim].p_win


def test_varje_attribut_namnges_med_nyckelns_namn():
    """Alla tal i filerna ska nämnas vid nyckelns namn, inte bara i prosa.

    Dokumentet är skrivet för en människa och använder svenska ord. Nyckeln
    måste ändå stå där, annars går raden inte att hitta i taktik- eller
    profilfilen. Flaggan `bluffkliv` är inget tal men hör till samma lista.
    """
    text = _text()
    nycklar = [
        *ANTAGANDEN,
        *BETEENDE,
        "bluffkliv",
        *PROFIL_NYCKLAR,
        *PROFIL_FÖRMÅGOR,
    ]
    saknas = [namn for namn in nycklar if f"`{namn}`" not in text]
    assert not saknas, f"spelaren.md nämner inte nyckeln: {saknas}"
