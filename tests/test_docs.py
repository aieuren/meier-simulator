"""Vaktar att README och koden beskriver samma spelare.

README drev iväg en gång: den beskrev rollerna "Ärlig-Adolf" och
"Rackar-Rakel" långt efter att registret bytt till Axel, Berit, Cecilia och
David. Exempelkommandona gick inte att köra. De här testerna läser README som
text och jämför mot registret, så glidningen upptäcks direkt.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from meier.agents.roster import ROSTER
from meier.opponents import describe_params

README = Path(__file__).resolve().parent.parent / "README.md"


def _text() -> str:
    return README.read_text(encoding="utf-8")


def _flat(text: str) -> str:
    """Radbrytningar i README ska inte kunna bryta en jämförelse."""
    return " ".join(text.split())


def test_readme_lists_exactly_the_registered_players():
    text = _text()
    for key, profile in ROSTER.items():
        assert f"`{key}`" in text, f"README saknar rollnyckeln {key}"
        assert profile.name in text, f"README saknar namnet {profile.name}"


def test_readme_has_no_dead_role_keys():
    """Gamla rollnamn får inte ligga kvar och se ut som om de fungerade."""
    text = _text()
    for dead in ("arling", "rackar", "kalkyl", "trygg"):
        assert dead not in text, f"README nämner den borttagna rollen '{dead}'"


def test_readme_parameters_match_the_roster():
    """Siffertabellen i README ska visa samma värden som registret."""
    text = _text()
    for profile in ROSTER.values():
        row = next(
            (ln for ln in text.splitlines() if ln.startswith(f"| `{profile.key}` |")),
            None,
        )
        assert row is not None, f"README saknar tabellrad för {profile.name}"
        cells = [c.strip() for c in row.split("|")[1:-1]]
        # Kolumnerna är nyckel, namn, profil, speltaktik och sedan de fyra talen.
        assert cells[2] == f"`{profile.profile_key}`", (
            f"{profile.name}: README visar profilen {cells[2]}, "
            f"koden har {profile.profile_key}"
        )
        assert cells[3] == f"`{profile.taktik.namn}`", (
            f"{profile.name}: README visar speltaktiken {cells[3]}, "
            f"koden har {profile.taktik.namn}"
        )
        shown = cells[4:8]
        expected = [
            profile.params.caution,
            profile.params.statistics_trust,
            profile.params.unpredictability,
            profile.params.opponent_profiling,
        ]
        tal = [float(c.replace(",", ".")) for c in shown]
        assert tal == pytest.approx(expected, abs=5e-4), (
            f"{profile.name}: README visar {shown}, koden har {expected}"
        )


def test_readme_plain_language_matches_generated_text():
    """Klartextraderna ska vara den text som describe_params() faktiskt ger."""
    text = _flat(_text())
    for profile in ROSTER.values():
        expected = _flat(
            describe_params(
                profile.params.caution,
                profile.params.statistics_trust,
                profile.params.unpredictability,
                profile.params.opponent_profiling,
            )
        )
        assert expected in text, (
            f"README:s klartext för {profile.name} stämmer inte med koden. "
            f"Koden ger: {expected}"
        )


def test_readme_cli_examples_use_real_roles():
    """Varje --role och varje rollargument i README måste finnas i registret."""
    text = _text()
    for match in re.finditer(r"--role\s+(\w+)", text):
        assert match.group(1) in ROSTER, f"README använder okänd roll: {match.group(1)}"
    for match in re.finditer(r"meier\.cli play ([\w\s]+)", text):
        for word in match.group(1).split():
            assert word in ROSTER, f"README spelar med okänd roll: {word}"
    for match in re.finditer(r'"role":\s*"(\w+)"', text):
        assert match.group(1) in ROSTER, f"README-API-exempel: okänd roll {match.group(1)}"


def test_readme_links_to_the_full_model():
    assert "docs/agent-model.md" in _text()


# -- docs/spela-meier.md: råden till den som spelar själv --------------------

SPELA = README.parent / "docs" / "spela-meier.md"


def _spela() -> str:
    return SPELA.read_text(encoding="utf-8")


def test_spela_meier_exists_and_is_linked_from_readme():
    assert SPELA.is_file(), "docs/spela-meier.md saknas"
    assert "docs/spela-meier.md" in _text(), "README länkar inte till Så spelar du Meier bra"


def test_spela_meier_keeps_the_eight_points():
    """Råden ska stå kvar som de skrevs, numrerade ett till åtta.

    De kom från någon som fick materialet utan att veta vilken spelare det kom
    ifrån, och de är det som ska gå att använda vid ett bord.
    """
    text = _spela()
    for nr in range(1, 9):
        assert f"**{nr}." in text, f"punkt {nr} saknas"


def test_spela_meier_says_what_the_measurements_support():
    """Dokumentet ska skilja på råden och vad siffrorna stödjer.

    Ett råd som inte går att belägga ska stå som obelagt, inte som mätt.
    """
    text = _flat(_spela())
    assert "Vad mätningarna stödjer" in text
    assert "Går inte att bekräfta" in text, "punkt 2 stöds inte av mätningarna"


# -- docs/om-meier-simulatorn.md: kompisversionen ---------------------------

OM_MEIER = README.parent / "docs" / "om-meier-simulatorn.md"
AGENT_MODEL = README.parent / "docs" / "agent-model.md"


def _om() -> str:
    return OM_MEIER.read_text(encoding="utf-8")


def test_om_meier_exists_and_is_linked_from_readme():
    assert OM_MEIER.is_file(), "docs/om-meier-simulatorn.md saknas"
    assert "docs/om-meier-simulatorn.md" in _text(), "README länkar inte till Om meier-simulatorn"


def test_om_meier_has_no_technical_installation_instructions():
    """Kompisversionen ska inte innehålla kommandon och installationssteg."""
    text = _om()
    for noise in ("pip install", "uvicorn", "pytest", "curl ", "export "):
        assert noise not in text, f"Om meier-simulatorn innehåller teknik: {noise!r}"


def test_player_table_lives_in_readme_only():
    """Spelarnas siffertabell ska stå på ett ställe, i README.

    Den stod i tre dokument, och tre tester höll tre kopior i takt. Frågan
    "vilka tal har Axel" ska ha ett svar.
    """
    for path in (OM_MEIER, AGENT_MODEL):
        text = path.read_text(encoding="utf-8")
        assert "../README.md" in text, f"{path.name} länkar inte till tabellen i README"
        for rubrik in ("| Namn | Roll |", "| Spelare | försiktighet |", "| Spelare | Försiktighet |"):
            assert rubrik not in text, f"{path.name} har en egen spelartabell"


def test_om_meier_describes_the_machine_not_its_results():
    """Om meier-simulatorn ska beskriva vad vi satt upp, inte vad simuleringarna gav.

    Mätvärden hör hemma i en rapport, inte i en beskrivning av maskinen. De
    åldras, de kräver en mätning för att verifieras, och de lockar till
    slutsatser om strategi som projektet inte är ute efter. Dokumentet får
    beskriva konstruktionen (vikter, trösklar, parametrar) men inte utfall
    (vinstfrekvens, blufffrekvens, synfrekvens, matchlängd).
    """
    text = _om()
    flat = _flat(text).lower()

    # Utfallstabeller: rubriker som sammanställer vad spelarna gjorde. Bara
    # tabellrader räknas, så att vanlig prosa som "bluffar inte" går fri.
    table_rows = [rad.lower() for rad in text.splitlines() if rad.lstrip().startswith("|")]
    for header in ("vinster", "bluffar i", "synar i"):
        assert not any(header in rad for rad in table_rows), (
            f"Om meier-simulatorn har en utfallstabell ({header!r}). Flytta mätvärden till "
            "en rapport – dokumentet ska beskriva maskinen."
        )

    # Mätvärdesmarkörer som bara hör hemma i en rapport.
    for marker in (
        "mätt över",
        "i snitt",
        "av 20 lägen",
        "av 20 utfall",
        "slumpmässig spelare skulle vinna",
        "ligger inom felmarginalen",
        "inga säkra slutsatser",
    ):
        assert marker not in flat, (
            f"Om meier-simulatorn innehåller mätvärdesmarkören {marker!r}. "
            "Dokumentet ska beskriva maskinen, inte resultaten."
        )

    # Ett påstående om vem som vinner mest/minst är en slutsats om utfall.
    for claim in ("vinner mest", "vinner minst", "förlorade nästan varje"):
        assert claim not in flat, f"Om meier-simulatorn drar en slutsats om utfall: {claim!r}"

    # Procenttal får bara stå i konstruktionsbeskrivningar: tärningarnas vikter,
    # bedömningstaket och spelarnas parametrar. Utfall ur en spelad match hör inte
    # hit. Listan är skiftlägesokänslig så att "Arean" räknas som "area".
    allowed = (
        "avlång",
        "vanlig kub",
        "hur mycket får bedömningen väga",
        "rymdvinkel",
        "area",
        "vikt",
    )
    for line in text.splitlines():
        if "%" not in line:
            continue
        low = line.lower()
        ok = line.strip().startswith("|") or any(ctx in low for ctx in allowed)
        assert ok, f"procenttal utan konstruktionssammanhang: {line!r}"


def test_om_meier_cumulative_dice_table_matches_the_rules():
    """Den kumulativa kolumnen ska räknas ur FACE_WEIGHTS, inte ur en kub.

    Kolumnen visar chansen att slå påståendet eller högre, eftersom det är
    synarens villkor: tärningarna ska nå upp till påståendet.
    """
    from meier import rules

    weights = dict(zip(range(1, 7), rules.FACE_WEIGHTS))

    def exact(value: int, w: dict[int, float]) -> float:
        total = sum(w.values()) ** 2
        hi, lo = divmod(value, 10)
        return w[hi] * w[lo] / total * (1 if hi == lo else 2)

    def cum(value: int, w: dict[int, float]) -> float:
        return sum(exact(v, w) for v in rules.RANKING if rules.compare(v, value) >= 0)

    kub = {i: 1.0 for i in range(1, 7)}
    text = _om()
    for value in rules.RANKING:
        label = "21 (Meier)" if value == 21 else str(value)
        row = next((ln for ln in text.splitlines() if ln.startswith(f"| {label} |")), None)
        assert row is not None, f"Om meier-simulatorn saknar raden {label}"
        cells = [c.strip() for c in row.split("|")[1:-1]]
        for cell, p in (
            (cells[1], exact(value, weights)),
            (cells[2], cum(value, weights)),
            (cells[3], cum(value, kub)),
        ):
            assert cell == f"{p * 100:.1f}".replace(".", ",") + " %", (
                f"{label}: dokumentet visar {cell}, koden ger {p * 100:.1f} %"
            )


def test_om_meier_explains_that_bluffing_comes_from_the_forced_raise():
    """Bluffens grund är tvånget att höja, inte psykologi.

    Dokumentet sa förut att en avslöjad bluff inte ger något, som om bluffen
    vore ett fritt val. I Meier måste varje påstående vara högre än det förra,
    så den som får tärningar under bordets nivå tvingas bluffa. Psykologin
    kommer ovanpå. Tabellen ska stämma med den regeln.
    """
    from meier import rules

    weights = dict(zip(range(1, 7), rules.FACE_WEIGHTS))
    total = sum(weights.values()) ** 2

    def p(v: int) -> float:
        hi, lo = divmod(v, 10)
        return weights[hi] * weights[lo] / total * (1 if hi == lo else 2)

    text = _om()
    flat = _flat(text).lower()

    for fel in (
        "en bluff som avslöjas ger dig alltså ingenting",
        "en bluff som avslöjas ger dig ingenting",
    ):
        assert fel not in flat, (
            f"Om meier-simulatorn säger {fel!r}. En bluff är ofta påtvingad av "
            "regeln att varje påstående måste vara högre."
        )

    assert "tvingas" in flat, "dokumentet ska säga att höjningstvånget tvingar fram bluffar"

    # Tabellen för tvingad bluff, avgränsad så att tärningstabellen inte blandas in.
    # Påståendet måste vara strikt högre, så även tärningar på bordets egen nivå
    # tvingar fram en bluff. Därför räknas "eller lägre".
    start = text.index("### Bluffen börjar med tvånget att höja")
    avsnitt = text[start : text.index("### Vad ett påstående kostar")]
    for prev in (43, 52, 63, 66):
        tvingad = sum(p(v) for v in rules.RANKING if rules.compare(v, prev) <= 0)
        rad = next(
            (ln for ln in avsnitt.splitlines() if ln.startswith(f"| {prev}")),
            None,
        )
        assert rad is not None, f"dokumentet saknar tvingad-bluff-raden {prev}"
        assert f"{tvingad * 100:.0f} %" in rad, (
            f"{rules.name(prev)}: dokumentet visar {rad!r}, koden ger {tvingad * 100:.0f} %"
        )


def test_om_meier_describes_axel_without_the_vague_phrase():
    """Axel ska beskrivas med vad som faktiskt gäller: fast räkneregel, ingen inlärning."""
    flat = _flat(_om()).lower()
    assert "spelar alltid likadant och ändrar sig aldrig" not in flat, (
        "Beskriv Axel konkret: fast räkneregel, lär sig inget om motståndarna"
    )
    assert "fast räkneregel" in flat, "dokumentet ska säga att Axel spelar en fast räkneregel"
    assert "lär sig inget" in flat, "dokumentet ska säga att Axel inte lär sig om motståndarna"


def test_om_meier_says_the_model_makes_the_move():
    """Kompisversionen ska beskriva arkitekturen som den är: modellen väljer draget.

    ``StrategicAgent`` låter LLM:en välja bland de lagliga dragen. En tidigare
    version av dokumentet sa motsatsen, att en gemensam beräkning tog beslutet
    och att modellen bara formulerade sig. Det stämde inte då och stämmer inte nu.
    """
    flat = _flat(_om()).lower()
    for fel in (
        "modellen får inte bestämma draget",
        "själva beslutet tas av en beräkning",
        "beräkning som är densamma för alla spelare",
    ):
        assert fel not in flat, (
            f"Om meier-simulatorn påstår {fel!r}. Modellen väljer draget i "
            "StrategicAgent; koden räknar bara upp de lagliga dragen."
        )
    assert "llm:en bestämmer draget" in flat, (
        "Om meier-simulatorn måste säga att LLM:en bestämmer draget"
    )
    assert "repliken" in flat and "byggs i koden" in flat, (
        "Dokumentet ska skilja på draget (modellen) och repliken (koden)"
    )


def test_om_meier_dice_table_matches_the_rules():
    """Tärningstabellen ska stämma med FACE_WEIGHTS, inte med en kub."""
    from meier import rules

    weights = {i: w for i, w in zip(range(1, 7), rules.FACE_WEIGHTS)}
    total = sum(weights.values()) ** 2
    text = _om()
    for value, label in ((21, "21 (Meier)"), (11, "11"), (65, "65")):
        hi, lo = divmod(value, 10)
        p = weights[hi] * weights[lo] / total * (1 if hi == lo else 2)
        shown = f"{p * 100:.1f}".replace(".", ",") + " %"
        row = next((ln for ln in text.splitlines() if ln.startswith(f"| {label}")), None)
        assert row is not None, f"Om meier-simulatorn saknar tärningsraden {label}"
        assert shown in row, f"{label}: Om meier-simulatorn borde visa {shown}, fick {row}"


def test_agents_md_examples_use_real_roles():
    """Även AGENTS.md ska bara nämna roller som finns."""
    agents = README.parent / "AGENTS.md"
    if not agents.is_file():
        return
    text = agents.read_text(encoding="utf-8")
    for match in re.finditer(r"--role\s+(\w+)", text):
        assert match.group(1) in ROSTER, f"AGENTS.md använder okänd roll: {match.group(1)}"
    for match in re.finditer(r"meier\.cli play ([\w\s]+)", text):
        for word in match.group(1).split():
            assert word in ROSTER, f"AGENTS.md spelar med okänd roll: {word}"


def test_om_meier_a_bluff_can_land_where_an_honest_raise_would():
    """Dokumentet säger att en bluff kan läggas där en ärlig höjning skulle ligga.

    Utan det avslöjar storleken handen: minsta klivet blir ett tecken på bluff.
    Testet kräver att taktiken ``tärning`` faktiskt lägger en bluff högre än
    minsta höjningen ibland, att ``minsta`` aldrig gör det, och att påståendet
    alltid är lagligt.
    """
    from meier import rules
    from meier.policy import AgentParams, BasePolicy

    def bluffs(claim_över, varv: int = 300) -> tuple[int, int]:
        """(antal minsta kliv, antal högre) när spelaren måste höja över egna tärningar."""
        minsta_kliv = annat = 0
        for _ in range(varv):
            for value in rules.RANKING:
                lagliga = rules.higher_options(value)
                if not lagliga:
                    continue
                claim = claim_över(value)
                assert claim in lagliga, (
                    f"bjöd {rules.name(claim)} över {rules.name(value)}"
                )
                if claim == lagliga[-1]:
                    minsta_kliv += 1
                else:
                    annat += 1
        return minsta_kliv, annat

    gissande = BasePolicy(params=AgentParams(), bluffkliv="tärning")
    _, annat_tärning = bluffs(
        lambda v: gissande.decide_claim(v, previous_claim=v).claim
    )
    assert annat_tärning > 0, "en bluff ska kunna ligga högre än minsta klivet"

    försiktig = BasePolicy(params=AgentParams(), bluffkliv="minsta")
    _, annat_minsta = bluffs(
        lambda v: försiktig.decide_claim(v, previous_claim=v).claim, varv=3
    )
    assert annat_minsta == 0, "utan flaggan ska bluffen alltid ta minsta klivet"


def test_om_meier_round_terminology_matches_the_engine():
    """En omgång tar slut vid syn, inte vid matchslut.

    Dokumentet säger: "En omgång går från första påståendet till dess att någon
    synar, eller till dess att ett Meier-påstående gått ett helt varv och den
    som satte det valt att slå om i stället för att syna." Testet spelar riktiga
    matcher och kontrollerar att varje omgång slutar med en livsförlust
    (undantaget Meier-varvet, som startar en ny omgång utan syn). Det fångar
    både feldelade omgångar och en text som lovar fel slut på omgången.
    """
    from meier.agents.roster import make_players
    from meier.session import Session

    text = _om()
    assert "till dess att någon synar" in text, (
        "Om meier-simulatorn måste definiera att en omgång slutar vid syn"
    )
    assert "Meier-påstående gått ett helt varv" in text, (
        "Om meier-simulatorn måste nämna Meier-varvet som det andra slutet"
    )
    assert "En match är många omgångar" in text, (
        "Om meier-simulatorn måste skilja omgång från match"
    )

    rounds_without_call = 0
    total_rounds = 0
    for _ in range(60):
        players, tracker = make_players(["axel", "berit", "cecilia", "david"])
        session = Session.new(players)
        session.tracker = tracker
        session.play_to_end()
        total_rounds += session.round
        rounds_without_call += sum(1 for e in session.log if e.kind == "lap")

    assert total_rounds > 300, "för få omgångar för att testet ska betyda något"
    # Meier-varvet är det enda undantaget, och det är sällsynt: kring 3 % i dag.
    # Taket står på 10 % och inte 5 %, för 600 omgångar ger en standardavvikelse
    # på ett par omgångar och provet föll på slumpen ungefär var tionde körning.
    assert rounds_without_call / total_rounds < 0.10, (
        f"{rounds_without_call} av {total_rounds} omgångar slutade utan syn; "
        "då är 'en omgång slutar vid syn' fel"
    )


REGLER = Path(__file__).resolve().parent.parent / "docs" / "regler" / "meier-regler.md"
GRANSKNING = Path(__file__).resolve().parent.parent / "docs" / "regler" / "granskning.md"


def test_regeltexten_finns():
    assert REGLER.exists(), "docs/regler/meier-regler.md saknas"
    text = _flat(REGLER.read_text(encoding="utf-8"))
    assert "regeltexten för Meier" in text
    assert "Sist kvar vinner" in text


def test_regeltextens_tabell_ar_identisk_med_rules_ranking():
    """Regeltabellen får inte glida ifrån koden."""
    from meier import rules

    text = REGLER.read_text(encoding="utf-8")
    # Hämta sifferraden ur tabellen, i ordning.
    rader = re.findall(r"^\|\s*\d+\s*\|\s*[⚀-⚅]\s*[⚀-⚅]\s*\|\s*\*{0,2}(\d{2})", text, re.M)
    assert rader, "kunde inte läsa poängordningen ur regeltabellen"
    assert [int(v) for v in rader] == list(rules.RANKING)


def test_regeltexten_namner_alla_tre_handlingar():
    text = _flat(REGLER.read_text(encoding="utf-8"))
    for handling in ("Slå", "Syna", "Skicka vidare"):
        assert handling in text, f"regeltexten saknar handlingen {handling}"


def test_regeltexten_tillater_lagre_forsta_bud():
    """Reglerna säger 'det sanna, ett högre eller ett lägre'."""
    text = _flat(REGLER.read_text(encoding="utf-8"))
    assert "lägre" in text
    assert "båda hållen" in text


def test_granskningen_redovisar_lagre_bud_avvikelsen():
    """Avvikelsen ska stå skriven, inte upptäckas på nytt varje gång."""
    assert GRANSKNING.exists(), "docs/regler/granskning.md saknas"
    text = _flat(GRANSKNING.read_text(encoding="utf-8"))
    assert "lägre" in text.lower()
    assert "strategival" in text.lower()


PDF = Path(__file__).resolve().parent.parent / "docs" / "regler" / "meier-regler.pdf"


def test_regel_pdf_finns_i_repot():
    assert PDF.exists(), "docs/regler/meier-regler.pdf saknas"
    assert PDF.stat().st_size > 50_000, "PDF:en ser trunkerad ut"


def test_regel_pdf_sager_samma_som_regeltexten():
    """PDF:en är originalet. Brödtexten ska stämma med den.

    Kräver pypdf. Saknas det hoppas testet över i stället för att falla, så att
    en mager testmiljö inte ger falskt larm.
    """
    pypdf = pytest.importorskip("pypdf")
    pdf_text = " ".join(" ".join(p.extract_text().split()) for p in pypdf.PdfReader(PDF).pages)
    flat = _flat(pdf_text)

    for regel in (
        "21 kallas Meier och är högst",
        "det sanna, ett högre värde eller ett lägre",
        "Den som slår måste alltså alltid påstå ett högre värde",
        "går bägaren till föregående spelare",
        "Meier kostar dubbelt",
        "Kommer bägaren ett helt varv tillbaka",
        # Regeln från 2026-12-21: den som satte påståendet får inte skicka
        # vidare när bägaren kommit tillbaka, utan måste syna eller höja.
        "får den spelaren inte skicka vidare utan måste syna eller höja",
        "får spelaren istället syna eller slå om",
    ):
        assert regel in flat, f"PDF:en saknar regeln: {regel}"

    # PDF:en säger påstående, inte bud. Ordvalet är bestämt från 2026-11-24.
    assert "bud" not in flat.lower().replace("budget", "")
    # Ordningen i PDF:en är Syna, Slå, Skicka vidare – den ordningen gäller.
    syna = flat.index("Syna: lyfter locket")
    sla = flat.index("Slå: avstår från att syna")
    skicka = flat.index("Skicka vidare: skickar bägaren")
    assert syna < sla < skicka, "PDF:ens ordning mellan syna, slå och skicka har ändrats"

    # PDF:en skriver Meier. Felstavningen får inte smyga in i regeltexten.
    assert "Mejer" not in flat
    regler = REGLER.read_text(encoding="utf-8")
    assert "Mejer" not in regler, "regeltexten stavar Meier fel"


def test_regeltexten_lankar_till_pdf_originalet():
    """PDF:en är originalet, men dess text upprepas inte i regeltexten."""
    text = _flat(REGLER.read_text(encoding="utf-8"))
    assert "meier-regler.pdf" in text
    assert "Vid tvekan gäller" in text
    assert "PDF:ens ordalydelse" not in text


def test_tolkningarna_ar_fa_och_utan_kodnamn():
    """Bryggan i slutet ska vara kort och handla om spelet, inte om koden."""
    text = REGLER.read_text(encoding="utf-8")
    assert "Några tolkningar för denna simulator" in text, (
        "regeltexten behöver en kort brygga till simulatorn"
    )
    avsnitt = text[text.index("Några tolkningar för denna simulator") :]
    punkter = [ln for ln in avsnitt.splitlines() if ln.startswith("- ")]
    assert 2 <= len(punkter) <= 6, (
        f"bryggan har {len(punkter)} punkter; håll den kort"
    )
    for namn in ("DIE_ELONGATION", "rules.", ".py", "`claim`", "BasePolicy"):
        assert namn not in avsnitt, f"bryggan läcker implementationsdetaljen {namn}"


def test_skicka_vidare_ar_utan_titt_i_regeltext_och_prompt():
    """Att titta är att syna. Regeln ska stå i både regeltext och LLM-prompt."""
    regler = _flat(REGLER.read_text(encoding="utf-8"))
    assert "tittar inte på tärningarna" in regler
    assert "gratis syn" in regler

    from meier.agents.player import MeierPlayerAgent

    prompt = MeierPlayerAgent._decide_context(
        None, 52, [61, 62, 63, 64, 65, 66], 3
    )
    assert "Du ser inte tärningarna" in prompt


def test_om_meier_does_not_claim_raises_are_always_one_step():
    """Dokumentet får inte påstå att *alla* höjningar är ett steg.

    ``decide_claim`` (sedda tärningar) höjer exakt ett steg, men ``decide_raise``
    (utan att titta) skalar med ``unpredictability`` och kan hoppa ända till Meier. Ett
    påstående om att höjningen "alltid" är ett steg beskriver bara det första
    beslutet.
    """
    text = _om()
    flat = " ".join(text.split()).lower()
    for claim in (
        "höjningen är alltid ett steg",
        "alltid ett steg, aldrig flera",
        "alltid på den minsta möjliga höjningen",
    ):
        assert claim not in flat, (
            f"Om meier-simulatorn påstår {claim!r}. Minsta höjning gäller bluffen över sedda "
            "tärningar; den som valt bort titten styr höjningen med unpredictability."
        )


def test_agent_model_has_no_forced_meier_call_rule():
    """Agentmodellen får inte beskriva synen på Meier som en påtvingad regel.

    Meier syns för att det är dyrt att bära påståendet, inte för att en regel säger
    det. Dokumentet måste skilja på regel och konsekvens.
    """
    text = AGENT_MODEL.read_text(encoding="utf-8")
    flat = " ".join(text.split()).lower()
    for claim in (
        "meier synas alltid",
        "ett meier-påstående synas alltid",
        "obligatoriskt",
    ):
        assert claim not in flat, (
            f"agent-model.md påstår {claim!r}. Ingen regel tvingar fram en syn på "
            "Meier; valet styrs av hållarvärdet."
        )


def test_agent_model_describes_three_legal_responses():
    """Dokumentet ska räkna upp alla tre lagliga svar på ett påstående."""
    text = AGENT_MODEL.read_text(encoding="utf-8")
    flat = " ".join(text.split()).lower()
    for word in ("syna", "skicka vidare", "slå"):
        assert word in flat


def test_agent_model_does_not_claim_the_policy_makes_the_decisions():
    """Dokumentet får inte påstå att draget ägs av policyn.

    Arkitekturen är att LLM:en väljer bland de lagliga dragen och att koden bara
    avgör legaliteten. Ett dokument som säger motsatsen beskriver en äldre
    version och lurar den som läser.
    """
    text = AGENT_MODEL.read_text(encoding="utf-8")
    flat = " ".join(text.split()).lower()
    for claim in (
        "draget ägs helt av policyn",
        "draget som spelas ägs av policyn",
        "llm:en formulerar bara repliken, inte draget",
    ):
        assert claim not in flat, (
            f"agent-model.md påstår {claim!r}. LLM:en fattar besluten; koden äger "
            "bara reglerna."
        )


def test_agent_model_names_the_legality_layer():
    """Dokumentet ska peka ut var reglerna bor."""
    text = AGENT_MODEL.read_text(encoding="utf-8")
    assert "meier/legality.py" in text


# -- Om meier-simulatorn: avsnittet om Axels speltaktik ---------------------

def test_axel_section_tables_match_the_policy():
    """Tabellerna om Axels speltaktik ska visa vad koden faktiskt gör.

    Avsnittet är skrivet för en människa, men siffrorna kommer ur ``BasePolicy``.
    Glider de isär är det dokumentet som är fel, inte koden.
    """
    from meier import policy, rules

    text = _om()
    assert "### En spelare utan LLM" in text, (
        "Om meier-simulatorn saknar avsnittet om spelaren utan LLM"
    )

    axel = policy.BasePolicy(
        policy.AgentParams(caution=0.5, statistics_trust=0.5, unpredictability=0.0, opponent_profiling=0.0)
    )

    # Öppningspåståendet: tabellen säger att agenten säger vad tärningarna visar.
    for shown in rules.RANKING:
        claim = axel.decide_claim(shown).claim
        assert claim == shown, (
            f"tabellen påstår sanning på {rules.name(shown)}, koden säger {rules.name(claim)}"
        )

    # Svaren: tabellen delar in påståendena i syna / skicka / slå.
    for claim in (21, 11, 22, 33, 44, 55, 66, 65, 64, 63):
        assert axel.decide_response(claim).action == "syna", f"koden synar inte {rules.name(claim)}"
    for claim in (62, 61, 54, 53, 52, 51, 43, 42, 41):
        assert axel.decide_response(claim).action == "skicka", f"koden skickar inte {rules.name(claim)}"
    for claim in (32, 31):
        assert axel.decide_response(claim).action == "slå", f"koden slår inte på {rules.name(claim)}"

    # Slag utan att titta: alltid minsta lagliga höjning.
    for claim in (31, 32, 41, 42, 43, 51, 52, 53, 54, 61, 62, 63, 64, 65, 66):
        assert axel.decide_raise(claim).claim == rules.next_higher(claim), (
            f"koden höjer inte minimalt över {rules.name(claim)}"
        )


def test_axel_section_says_there_is_no_voluntary_bluff():
    """Avsnittet ska säga att Axel inte bluffar frivilligt.

    Han säger vad tärningarna visar. Bluff förekommer bara när regeln tvingar
    fram en höjning som tärningarna inte täcker. Texten måste stämma med koden.
    """
    from meier import policy, rules

    text = _om()
    flat = " ".join(text.split())

    axel = policy.BasePolicy(
        policy.AgentParams(caution=0.5, statistics_trust=0.5, unpredictability=0.0, opponent_profiling=0.0)
    )
    for shown in rules.RANKING:
        assert axel.decide_claim(shown).claim == shown, (
            f"koden påstår inte tärningarna på {rules.name(shown)}"
        )

    assert "säger vad tärningarna visar" in flat.lower(), (
        "Avsnittet förklarar inte att Axel säger tärningarnas värde."
    )
    # Det får inte stå kvar att han höjer ett steg på låga tärningar.
    for stale in (
        "Har du 43 eller lägre, säg ett steg över",
        "säger han ett steg över tärningarna",
    ):
        assert stale not in flat, f"Avsnittet beskriver fortfarande en frivillig bluff: {stale!r}"


def test_docs_say_the_shaker_may_always_look():
    """Reglerna låter spelaren lyfta på locket på sitt eget slag.

    Det får inte finnas en enda mening i dokumentationen som säger att den som
    slår är förbjuden att titta. Att avstå är ett eget val och ska beskrivas som
    fintaktik, inte som ett tvång.
    """
    from meier.agents.player import MeierPlayerAgent

    for path in (REGLER, OM_MEIER, AGENT_MODEL, README):
        flat = _flat(path.read_text(encoding="utf-8"))
        for forbud in (
            "får inte lyfta på locket",
            "får inte titta",
            "måste inte titta",
        ):
            assert forbud not in flat, f"{path.name} förbjuder titten: {forbud!r}"

    regler = _flat(REGLER.read_text(encoding="utf-8"))
    assert "får alltså alltid lyfta på locket och se sina egna tärningar" in regler
    assert "eget val" in regler

    # Prompten för själva slaget ska erbjuda titten.
    agent = MeierPlayerAgent.__new__(MeierPlayerAgent)
    shake = MeierPlayerAgent._shake_choice_context(agent, 44)
    assert "får lyfta på det" in shake
    assert "Valet är ditt" in shake


def test_unseen_prompt_says_the_choice_is_already_made():
    """Utan att titta ska prompten säga att spelaren redan valt bort titten.

    Annars läser modellen de två situationerna som samma och tror att den kan
    titta även när den redan avstått.
    """
    from meier.agents.player import MeierPlayerAgent

    unseen = MeierPlayerAgent._unseen_announce_context(None, 44, [51, 52, 53])
    assert "har valt att inte lyfta på locket" in unseen
    assert "Du har redan valt bort titten" in unseen


def test_ordet_bud_finns_inte_i_dokumentationen():
    """Spelet säger påstående. Det gamla ordet "bud" ska bort ur all prosa.

    "bjuda", "erbjuda", "inbjuda" och "förbjuda" är andra ord och rörs inte.
    """
    rot = Path(__file__).resolve().parent.parent
    falska = re.compile(r"\b(bjud\w*|erbjud\w*|inbjud\w*|förbjud\w*|utbjud\w*)\b", re.I)
    kvar = []
    for path in sorted(rot.glob("*.md")) + sorted(rot.glob("docs/**/*.md")):
        text = path.read_text(encoding="utf-8")
        # Historiska kodnamn i backticks är litterala och får stå kvar.
        text = re.sub(r"`[^`\n]*`", " ", text)
        text = falska.sub(" ", text)
        for match in re.finditer(r"\b(bud|budet|buden|buds|över bud)\b", text, re.I):
            rad = text.count("\n", 0, match.start()) + 1
            kvar.append(f"{path.relative_to(rot)}:{rad}: {match.group(0)}")
    assert not kvar, "ordet 'bud' finns kvar:\n" + "\n".join(kvar)


def test_koden_sager_pastaende_inte_bud():
    """Handlingsetiketten ska heta "påstå" i både motor, analys och UI."""
    rot = Path(__file__).resolve().parent.parent
    for rel in ("meier/session.py", "meier/match.py", "meier/policy.py", "meier/analysis.py"):
        text = (rot / rel).read_text(encoding="utf-8")
        assert '"bud"' not in text, f"{rel} använder fortfarande handlingsetiketten 'bud'"
    app_js = (rot / "meier/web/static/app.js").read_text(encoding="utf-8")
    # Raden skrivs av servern (public/internal), så etiketten finns bara på ett
    # ställe. UI:t ska inte bygga egna handlingsnamn vid sidan av.
    assert "e.public" in app_js, (
        "UI:t ska skriva loggraden som servern beskriver den, inte bygga egna etiketter"
    )
    session_py = (rot / "meier/session.py").read_text(encoding="utf-8")
    assert "påstår" in session_py, "serverns rad för ett påstående ska säga påstår"


def test_axel_section_call_odds_are_real_numbers():
    """Texten säger att synen vinner i 96 fall av 100 på 11 och 65 på 64.

    Siffrorna ska komma ur ``CALL_ODDS``, inte ur lösa antaganden. Glider de
    isär ska testet falla.
    """
    from meier import policy

    text = _om()
    flat = " ".join(text.split())

    p11 = round(policy.CALL_ODDS[11].p_win * 100)
    p22 = round(policy.CALL_ODDS[22].p_win * 100)
    p64 = round(policy.CALL_ODDS[64].p_win * 100)

    assert f"vinner synen i {p11} fall av 100" in flat, (
        f"Texten anger inte att synen vinner i {p11} fall av 100 på 11."
    )
    assert f"vinner synen i {p22}" in flat, (
        f"Texten anger inte att synen vinner i {p22} fall på 22."
    )
    assert f"Vid 64 vinner synen fortfarande i {p64} fall av 100" in flat, (
        f"Texten anger inte att synen vinner i {p64} fall av 100 på 64."
    )


def test_axel_section_says_calls_get_easier_on_higher_claims():
    """Synen lyckas oftare ju högre påståendet är. Riktningen är lätt att vända fel.

    p_win faller monotont längs RANKING, så ett starkare påstående ger en
    säkrare syn. Texten ska säga det, inte motsatsen.
    """
    from meier import policy, rules

    p = [policy.CALL_ODDS[v].p_win for v in rules.RANKING]
    assert all(a >= b for a, b in zip(p, p[1:])), "p_win ska falla med svagare påstående"
    assert (
        policy.CALL_ODDS[11].p_win
        > policy.CALL_ODDS[64].p_win
        > policy.CALL_ODDS[63].p_win
    )

    flat = " ".join(_om().split())
    assert "Chansen stiger alltså ju högre påståendet är" in flat
    assert "ju högre påståendet är, för då är det allt mindre" in flat
    # Den felvända formuleringen ska inte kunna smyga tillbaka.
    assert "Chansen faller alltså ju närmare Meier" not in flat
    assert "Han synar helst de låga påståendena" not in flat


def test_axel_section_puts_the_boundary_where_the_policy_puts_it():
    """Dokumentet ska säga var gränsen går, inte var den råkade hamna i en mätning."""
    from meier import policy, rules

    flat = " ".join(_om().split())

    axel = policy.BasePolicy(
        policy.AgentParams(caution=0.5, statistics_trust=0.5, unpredictability=0.0, opponent_profiling=0.0)
    )
    assert axel.decide_response(63).action == "syna"
    assert axel.decide_response(62).action == "skicka"
    assert "Därför går gränsen mellan 63 och 62" in flat
    # Det näst starkaste påståendet synas också, och skälet står i texten.
    assert axel.decide_response(11).action == "syna"
    assert "På 11 vinner synen nästan alltid" in flat
    assert rules.name(11) == "11"


def test_axel_section_marks_the_example_part_as_constructed():
    """Exempelpartiet ska stå som iscensatt.

    Alla tre spelarna följer räkneregeln i exemplet, men i en riktig match kan
    Berit och Cecilia fatta sina beslut med en LLM. Utan den upplysningen läser
    man exemplet som en vanlig match. Varje drag ska dessutom vara det maskinen
    gör med spelarens profil, inte Axels tabell på en annan profil.
    """
    flat = " ".join(_om().split())
    assert "Partiet nedan är iscensatt" in flat
    assert "Alla tre spelar med räkneregeln" in flat
    assert "i en riktig match kan Berit och Cecilia fatta sina beslut med en LLM" in flat
    assert "Cecilia får 51" in flat and "**skicka vidare**" in flat, (
        "exemplets svar ska vara spelarnas egna, inte Axels"
    )


def test_axel_section_says_the_bluff_ban_is_a_design_choice():
    """Att Axel inte bluffar är ett val i konstruktionen, inte en upptäckt.

    Avsnittet får inte påstå att en bluff vore olönsam i största allmänhet.
    """
    flat = " ".join(_om().split())
    assert "Därför att vi byggde honom så" in flat
    assert "Bluffen" in flat and "bortvald i konstruktionen" in flat
    assert "inte upptäckt som olönsam" in flat


def test_axel_section_example_part_moves_match_the_policy():
    """Varje drag i exempelpartiet ska vara det regeln faktiskt väljer."""
    from meier import policy, rules

    axel = policy.BasePolicy(
        policy.AgentParams(caution=0.5, statistics_trust=0.5, unpredictability=0.0, opponent_profiling=0.0)
    )
    assert axel.decide_response(31).action == "slå"
    assert axel.decide_response(41).action == "skicka"
    assert axel.decide_response(63).action == "syna"
    assert axel.decide_claim(31, previous_claim=41).claim == 42
    # Berit är tvingad att höja över 62 och säger 63; hennes tärningar ligger
    # under, så påståendet förlorar.
    assert rules.is_higher(63, 31)


# -- Leverantörsbeslutet ----------------------------------------------------

PROJECT = README.parent

#: Leverantörer som prövats och valts bort. De får inte smyga tillbaka.
#: Namnen byggs av delar, så att den här filen inte matchar sig själv.
_REJECTED = ("anthro" + "pic", "clau" + "de", "sk-" + "ant")


def _source_files() -> list[Path]:
    out: list[Path] = []
    for pattern in ("meier/**/*.py", "meier/web/static/*.js", "tests/*.py"):
        out.extend(PROJECT.glob(pattern))
    out.extend([PROJECT / "run.sh", README])
    return sorted(p for p in out if p.is_file())


def test_rejected_provider_stays_out_of_the_code():
    """Den bortvalda leverantören används inte. Inget spår får ligga kvar.

    Frågan har återkommit flera gånger. Det här testet gör beslutet
    verkställigt: lägger någon tillbaka providern faller sviten, och då syns
    det direkt i stället för att frågan öppnas igen.
    """
    offenders: list[str] = []
    for path in _source_files():
        text = path.read_text(encoding="utf-8").lower()
        for word in _REJECTED:
            if word in text:
                offenders.append(f"{path.relative_to(PROJECT)}: {word}")
    assert not offenders, "Bortvald leverantör finns kvar: " + ", ".join(offenders)


def test_agents_md_states_the_provider_decision():
    """AGENTS.md ska bära beslutet, så nästa session läser det först."""
    text = (PROJECT / "AGENTS.md").read_text(encoding="utf-8")
    assert "Gemini only" in text
    assert "endast" in text or "only" in text
    # Beslutet ska ligga högt upp, inte begravt i historiken.
    assert text.index("Gemini only") < 3000


def test_code_docs_do_not_claim_the_policy_makes_the_decisions():
    """Samma sak i kodens docstrings: med LLM är det modellen som väljer.

    ``policy.py`` och ``match.py`` beskrev länge en äldre arkitektur där policyn
    alltid ägde draget och LLM:en bara fick föreslå. Den som läste koden fick då
    en bild som inte stämde med vad som spelas.
    """
    stale = (
        "draget som spelas ägs av policyn",
        "draget ägs ändå av policyn",
        "tyst återgång till baspolicyn",
    )
    meier = README.parent / "meier"
    for path in sorted(meier.rglob("*.py")):
        flat = " ".join(path.read_text(encoding="utf-8").split()).lower()
        for claim in stale:
            assert claim not in flat, f"{path.relative_to(meier.parent)} påstår {claim!r}."


def test_om_meier_says_a_claim_can_be_lower_higher_and_true():
    """Reglerna tillåter påståenden under, på och över tärningarna."""
    flat = " ".join(_om().split())
    assert "det tärningarna visar, ett lägre och ett högre" in flat
    assert "Räkneregeln lägger sig aldrig under tärningarna" in flat


def test_om_meier_does_not_call_the_risk_bearer_hallare():
    """Riskbäraren hette två saker förut; nu står båda utskrivna i stället."""
    assert "hållar" not in _flat(_om()).lower()


def test_om_meier_keeps_the_reading_cost_free_of_roster_numbers():
    """Anropskostnaden får inte hänga på antalet spelare."""
    flat = " ".join(_om().split())
    assert "tolv anrop per match" not in flat
