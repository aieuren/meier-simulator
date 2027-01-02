"""Låset på ``docs/spelaren.md``: tabellerna ska visa vad koden gör.

Filen är skriven för en människa och bär ett antal tabeller och trösklar.
Ingen av dem räknades om av någon test, till skillnad från grannfilerna, så
siffrorna kunde glida tyst. Proven här räknar om tabellerna ur ``Tal``,
``AgentParams``, ``CALL_ODDS`` och ``BasePolicy``, i samma form som
``test_axel_section_tables_match_the_policy`` i ``test_docs.py``.

Glider de isär är det dokumentet som är fel, inte koden. Byts ett tal i koden
med flit ska texten ändras medvetet, inte tyst.

Motståndarkollen väger bilden mot tärningarna i ``belief``, så tröskeltabellen
räknas om ur koden som de andra. Bilden i exemplet är bordets egen frekvens,
dubblad för bluffaren och halverad för den ärliga.
"""

import random
import re
from collections import Counter
from dataclasses import replace
from pathlib import Path

from meier import policy, rules
from meier.policy import CALL_ODDS, START_BLUFF_LEVEL, AgentParams, BasePolicy, Tal
from meier.taktik import ANTAGANDEN, BETEENDE, PROFIL_ANDELAR, PROFIL_FÖRMÅGOR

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
    params.setdefault("oförutsägbarhet", 0.0)
    return BasePolicy(
        params=AgentParams(**params),
        tal=replace(Tal(), **tal),
        rng=random.Random(7),
        sätt_att_bluffa=val.get("sätt_att_bluffa", "minsta"),
    )


def _bastaktik(oförutsägbarhet: float) -> BasePolicy:
    """Bastaktikens fil med profilen varierad — exemplet i avsnittet om oförutsägbarhet."""
    from meier.taktik import TAKTIKER, ladda_taktik

    taktik = ladda_taktik(TAKTIKER / "default.yaml")
    return BasePolicy(
        params=AgentParams(försiktighet=0.5, oförutsägbarhet=oförutsägbarhet),
        tal=taktik.tal,
        taktikregler=taktik.taktikregler,
        rng=random.Random(7),
        sätt_att_bluffa=taktik.sätt_att_bluffa,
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


def _synvärde(claim: int, q: float, annans_liv: float = 0.5, eget_liv: float = 1.0) -> float:
    """Tabellernas "Syna är värt": synens spelvärde med båda livsvikterna."""
    return CALL_ODDS[claim].ev_call(q, annans_liv, eget_liv)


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

    # Och tvärtom: en ny rubrik får inte smyga in utan att stå i listan. Bara
    # avsnitten (##/###) ska med; ####-rubrikerna hör till avsnittet ovanför.
    avsnitt = [
        _ankare(rad.lstrip("#"))
        for rad in text.splitlines()
        if rad.startswith("### ") and rad.strip() != "### Innehåll"
    ]
    olistade = [namn for namn in avsnitt if namn not in länkar]
    assert not olistade, f"Innehåll saknar avsnitten: {olistade}"


# -- tabellerna ---------------------------------------------------------------


def test_forsiktigheten_vager_eget_liv():
    """Vikten är 0,5 + försiktigheten, och den syns i värdet och i tröskeln."""
    text = _text()
    rader = _tabell("### Profil-värde: Försiktighet")
    for försiktighet, vikt, synvärde, tröskel in rader:
        p = _policy(försiktighet=_andel(försiktighet))
        assert round(p.egen_liv_vikt(), 2) == _tal(vikt), (
            f"försiktighet {försiktighet}: eget liv väger {p.egen_liv_vikt():.2f}"
        )
        q = p.belief(63)
        assert round(_synvärde(63, q, eget_liv=p.egen_liv_vikt()), 2) == _tal(synvärde), (
            f"försiktighet {försiktighet}: synen på 63 är värd "
            f"{_synvärde(63, q, eget_liv=p.egen_liv_vikt()):.2f}"
        )
        assert rules.name(_synar_från(p)) == tröskel.strip(), (
            f"försiktighet {försiktighet}: koden synar från {rules.name(_synar_från(p))}"
        )

    # En syn på 63 vinner i 58 fall av 100, som texten säger.
    assert round(100 * CALL_ODDS[63].p_win) == 58
    assert "tärningarna ligger under påståendet i 58 fall av 100" in " ".join(text.split())


def test_vardet_av_annans_liv_flyttar_troskeln():
    """Exemplet under Värdet av annans liv: 0,5 ger 62, 1,0 ger 61."""
    text = " ".join(_text().split())
    assert "höjningar från 63 och uppåt" in text
    assert "syna redan från till exempel 62" in text

    halvt = _policy(värdet_av_annans_liv=0.5)
    helt = _policy(värdet_av_annans_liv=1.0)
    assert rules.name(_synar_från(halvt)) == "63"
    assert rules.name(_synar_från(helt)) == "62"


def test_oforutsagbarheten_ger_fordelningen_i_tabellen():
    """Slumpen avgör bara när två svar är nästan lika bra — som vid 63."""
    rader = _tabell("### Profil-värde: Oförutsägbarhet")
    assert len(rader) == 3, f"tabellen har {len(rader)} rader"

    def fördelning(oförutsägbarhet: float, claim: int = 63, n: int = 20000) -> dict[str, int]:
        p = _bastaktik(oförutsägbarhet)
        drag = Counter(p.decide_response(claim).action for _ in range(n))
        ut = {namn: round(100 * drag[namn] / n) for namn in ("skicka", "slå", "syna")}
        # "aldrig" är noll, men texten skiljer inte på 0 % och aldrig.
        return {namn: (0 if antal == 0 else antal) for namn, antal in ut.items()}

    ordning = ("skicka", "slå", "syna")
    for rad in rader:
        oförutsägbarhet = _andel(rad[0])
        p = _bastaktik(oförutsägbarhet)
        beräknat = fördelning(oförutsägbarhet)
        for namn, cell in zip(ordning, rad[1:4]):
            if cell.strip() == "aldrig":
                väntat = 0
            elif cell.strip() == "alltid":
                väntat = 100
            else:
                väntat = _procent(cell)
            assert abs(beräknat[namn] - väntat) <= 2, (
                f"oförutsägbarhet {rad[0]}, {namn}: tabellen säger {väntat} %, "
                f"koden ger {beräknat[namn]} %"
            )
        # Sista kolumnen: hur ofta spelaren tittar när den höjer.
        tittar = 100 - round(100 * sum(p.avstår_titten() for _ in range(20000)) / 20000)
        if rad[4].strip() == "alltid":
            väntat_titt = 100
        else:
            väntat_titt = _procent(rad[4])
        assert abs(tittar - väntat_titt) <= 2, (
            f"oförutsägbarhet {rad[0]}: koden tittar {tittar} %, tabellen {rad[4]}"
        )

    # "Vid 66 är synen klart bäst. Där viker bara den mest oförutsägbara av."
    for oförutsägbarhet in (0.0, 0.5):
        p = _bastaktik(oförutsägbarhet)
        assert {p.decide_response(66).action for _ in range(300)} == {"syna"}
    avvikare = _bastaktik(1.0)
    andel = sum(
        1 for _ in range(20000) if avvikare.decide_response(66).action != "syna"
    ) / 20000
    assert abs(100 * andel - 8) <= 2, f"koden viker av i {100 * andel:.0f} fall av 100"
    assert "8 fall av 100" in " ".join(_text().split())

    # Taket står inte i någon fil, och det säger texten.
    text = " ".join(_text().split())
    assert "högst 0,3 liv" in text
    assert not any("svaj" in namn for namn in Tal.__dataclass_fields__)


def test_avsta_titt_tabellen_ar_forutsagbarheten_ganger_andelen():
    """Chansen att avstå är oförutsägbarheten gånger andel_slag_utan_titt."""
    rader = _tabell("### Beteende-attribut: Andel slag utan titt")
    förväntat = {"0": 0.0, "0,2": 0.10, "0,5": 0.25}
    for rad in rader:
        p = _policy(oförutsägbarhet=_andel(rad[0]), andel_slag_utan_titt=0.5)
        antal = sum(p.avstår_titten() for _ in range(20000))
        andel = antal / 20000
        assert abs(andel - förväntat[rad[0].strip()]) <= 0.015, (
            f"oförutsägbarhet {rad[0]}: koden avstår {andel:.3f}, tabellen säger {rad[1]}"
        )
    text = " ".join(_text().split())
    assert "1 gång av 10" in text and "1 gång av 4" in text


def test_bluffsattsexemplet_ger_fordelningen_i_tabellen():
    """Med tärning ska bluffen se ut som en ärlig höjning, alltså som tärningarna."""
    text = " ".join(_text().split())
    assert "62 (10 %), 63–65 (47 %), ett par (37 %) eller Meier (6 %)" in text

    p = _policy(sätt_att_bluffa="trolig")
    drag = Counter(p.decide_claim(43, previous_claim=61).claim for _ in range(20000))
    par = {11, 22, 33, 44, 55, 66}

    def andel(celler: set[int]) -> int:
        return round(100 * sum(drag[c] for c in celler) / 20000)

    assert abs(andel({62}) - 10) <= 2
    assert abs(andel({63, 64, 65}) - 47) <= 2
    assert abs(andel(par) - 37) <= 2
    assert abs(andel({rules.MEIER}) - 6) <= 2

    # "minsta" är den billigaste lögnen, alltså alltid ett steg.
    assert "Med minsta tar spelaren alltid minsta möjliga steg" in " ".join(_text().split())
    minst = _policy(sätt_att_bluffa="minsta")
    for _ in range(200):
        assert minst.decide_claim(43, previous_claim=61).claim == 62


def test_misstrotabellen_foljer_formeln():
    """Misstron höjer tron, och tabellens rader är höjningar av olika längd."""
    rader = _tabell("### Antagande: Misstro mot små höjningar")
    for rad in rader:
        höjning = rad[0].split(",")[0]
        förra, nya = (int(tal) for tal in höjning.split("→"))
        kliv = rules.rank(förra) - rules.rank(nya)
        for cell, misstro in zip(rad[1:], (0.0, 0.5, 1.0)):
            q = _policy(misstro_mot_små_höjningar=misstro).belief(
                nya, kliv=kliv, tittade=True
            )
            assert round(100 * q) == _procent(cell), (
                f"{höjning} vid misstro {misstro}: koden tror {100 * q:.0f} %, "
                f"tabellen {cell}"
            )

    # "Vid m = 0,5 synar en misstänksam spelare höjningen 61 → 62, som annars
    # skickas vidare."
    from meier.agents.roster import make_rule_player

    misstänksam = make_rule_player("cecilia").policy
    assert misstänksam.decide_response(62, kliv=1, tittade=True).action == "syna"
    assert _policy().decide_response(62, kliv=1, tittade=True).action == "skicka"
    assert "Stora hopp rör sig inte alls." in " ".join(_text().split())


def test_synrisktabellen_visar_vad_skicka_och_syna_ar_värda():
    """Två justeringar, samma påstående: värdet av att skicka flyttar sig, inte synens."""
    rader = _tabell("### Antagande: Justering av risken att bli synad")
    for justering, skicka, syna, svar in rader:
        p = _policy(justering_av_risken_att_bli_synad=_andel(justering))
        q = p.belief(63)
        assert round(p._hold_value(63, q), 2) == _tal(skicka), (
            f"justering {justering}: skicka är värt {p._hold_value(63, q):.2f}"
        )
        assert round(_synvärde(63, q, eget_liv=p.egen_liv_vikt()), 2) == _tal(syna), (
            f"justering {justering}: syna är värt "
            f"{_synvärde(63, q, eget_liv=p.egen_liv_vikt()):.2f}"
        )
        assert p.decide_response(63).action == _svar(svar)


def test_bluffoppningstabellen_visar_oppningens_tro():
    """En öppning kan vara frivilligt falsk, så tärningarna säger inget om den."""
    rader = _tabell("### Antagande: Antagen bluffrisk i öppningen")
    for andel, skicka, syna, svar in rader:
        p = _policy(antagen_bluffrisk_i_öppningen=_andel(andel))
        q = p.belief(66, situation=policy.OPENING)
        assert round(q, 2) == _andel(andel), "tron på en öppning ska vara talet självt"
        assert round(p._hold_value(66, q), 2) == _tal(skicka), (
            f"antagen_bluffrisk_i_öppningen {andel}: skicka är värt {p._hold_value(66, q):.2f}"
        )
        assert round(_synvärde(66, q, eget_liv=p.egen_liv_vikt()), 2) == _tal(syna), (
            f"antagen_bluffrisk_i_öppningen {andel}: syna är värt "
            f"{_synvärde(66, q, eget_liv=p.egen_liv_vikt()):.2f}"
        )
        assert p.decide_response(66, situation=policy.OPENING).action == _svar(svar)


def test_motstandarkoll_tabellen_visar_blandningen():
    """Bilden flyttar tron, och tabellens rader är kollens tre steg.

    Spelaren synar från det lägsta påstående där synen har positivt spelvärde.
    Bilden är bordets frekvens, dubblad för en bluffare och halverad för en ärlig
    motståndare; med 0 ska kolumnerna vara lika, för då spelar bara tärningarna.
    """
    rader = _tabell("### Profil-värde: Motståndarkoll")
    assert len(rader) == 3, f"tabellen har {len(rader)} rader"
    bilder = (
        ("bluffaren", START_BLUFF_LEVEL * 2.0),
        ("den ärliga", START_BLUFF_LEVEL * 0.5),
    )
    for rad in rader:
        p = _policy(motståndarkoll=_andel(rad[0]))
        for (namn, bild), cell in zip(bilder, rad[1:]):
            if cell.strip() == "aldrig":
                assert not [
                    c
                    for c in rules.RANKING
                    if p.decide_response(c, opponent_q=bild).action == "syna"
                ], f"motståndarkoll {rad[0]}: koden synar {namn} på något påstående"
                continue
            assert rules.name(_synar_från(p, opponent_q=bild)) == cell.strip(), (
                f"motståndarkoll {rad[0]}: koden synar {namn} från "
                f"{rules.name(_synar_från(p, opponent_q=bild))}"
            )


def test_tron_ar_en_blandning_av_oddsen_och_bilden():
    """Formeln i texten ska vara den koden räknar med."""
    text = " ".join(_text().split())
    assert "50 % vid 0, 70 % vid 0,5 och 90 % vid 1" in text

    def blanda(odds: float, koll: float, bild: float) -> float:
        return (1.0 - koll) * odds + koll * bild

    for koll, väntat in ((0.0, 50), (0.5, 70), (1.0, 90)):
        assert round(100 * blanda(0.5, koll, 0.9)) == väntat

    for koll in (0.0, 0.5, 1.0):
        p = _policy(motståndarkoll=koll)
        for claim in rules.RANKING:
            tärningar = CALL_ODDS[claim].p_win
            assert p.belief(claim, 0.9) == blanda(tärningar, koll, 0.9), (
                f"motståndarkoll {koll}: tron på {rules.name(claim)} följer inte blandningen"
            )
        # Utan bild är tron alltid tärningarnas, hur hög kollen än är.
        assert p.belief(63) == CALL_ODDS[63].p_win


def test_platsen_sist_i_varvet_vager_som_motstandarkollen():
    """Samma tal avgör hur dyrt passet är när nästa spelare vet svaret."""
    for koll in (0.0, 0.25, 1.0):
        p = _policy(motståndarkoll=koll)
        vanlig, _ = p._p_testad(54)
        falskt, sant = p._p_testad(54, svar_kvar=1, tittade=True)
        assert abs(falskt - (vanlig + koll * (1.0 - vanlig))) < 1e-9, (
            f"motståndarkoll {koll}: ett falskt påstående synas {falskt:.3f} gånger"
        )
        assert abs(sant - vanlig * (1.0 - koll)) < 1e-9, (
            f"motståndarkoll {koll}: ett sant påstående synas {sant:.3f} gånger"
        )
    # Med 0 behandlas den som tittat som vilken spelare som helst.
    utan = _policy(motståndarkoll=0.0)
    assert utan._p_testad(54, svar_kvar=1, tittade=True) == utan._p_testad(54)


def test_minnestabellen_ar_rakneexempel_som_stammer():
    """Fönstret klipper bort det gamla: 3 bluffar av 20, sedan 8 av 10."""
    text = " ".join(_text().split())
    assert "11 bluffar av 30 (37 %)" in text
    assert "8 bluffar av 10 (80 %)" in text
    assert 3 + 8 == 11
    assert round(100 * 11 / 30) == 37
    assert 100 * 8 / 10 == 80


def test_varje_attribut_namnges_med_nyckelns_namn():
    """Alla tal i filerna ska nämnas vid nyckelns namn, inte bara i prosa.

    Dokumentet är skrivet för en människa och använder svenska ord. Nyckeln
    måste ändå stå där, annars går raden inte att hitta i taktik- eller
    profilfilen. Flaggan `sätt_att_bluffa` är inget tal men hör till samma lista.
    """
    text = _text()
    nycklar = [
        *ANTAGANDEN,
        *BETEENDE,
        "sätt_att_bluffa",
        *PROFIL_ANDELAR,
        *PROFIL_FÖRMÅGOR,
    ]
    saknas = [namn for namn in nycklar if f"`{namn}`" not in text]
    assert not saknas, f"spelaren.md nämner inte nyckeln: {saknas}"
