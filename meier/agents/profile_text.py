"""Profilen som **prosa**, inte som formel.

Parametrarna ``försiktighet``, ``statistiktilltro``, ``oförutsägbarhet`` och ``motståndarkoll``
beskriver en människa. Tidigare matades de in i en formel som räknade fram
draget, vilket gjorde varje spelare till samma algoritm med olika tal. Här
översätts de i stället till en beskrivning som LLM:en får läsa, så att modellen
kan spela *som* den personen i stället för att räkna som en tabell.

Måtten är underlag, inte dom. De säger hur en spelare brukar bete sig — inte
vilket drag som är rätt i en viss situation.
"""

from __future__ import annotations

from ..policy import AgentParams


#: Fem nivåer. Tre slog ihop spelare som registret med flit skiljer på
#: (David 0,65 och Cecilia 0,50 blev samma text), och då tappar profilen sitt
#: syfte.
_LEVELS: tuple[str, ...] = ("mycket låg", "låg", "medel", "hög", "mycket hög")


def level_name(value: float) -> str:
    """Den grova nivån för ett parametervärde, som ett ord.

    Används både i beskrivningen till modellen och när en serie ska gruppera
    spelare efter förmåga. Samma indelning på båda ställena, annars kan texten
    säga "hög" om en spelare som statistiken kallar "medel".
    """
    idx = min(len(_LEVELS) - 1, int(value * len(_LEVELS)))
    return _LEVELS[idx]


def _level(value: float) -> str:
    return level_name(value)


def _scale(value: float) -> str:
    """Värdet som en läsbar siffra, så två spelare aldrig blir identiska i text."""
    return f"{round(value * 100)}"


#: Vad respektive nivå betyder i ord, per egenskap.
_FÖRSIKTLIGHET = {
    "mycket låg": "Du tar stora risker och synar hellre än lägger dig.",
    "låg": "Du tar gärna chansen även när det kan kosta ett liv.",
    "medel": "Du väger chansen att vinna mot risken att förlora ett liv.",
    "hög": "Du undviker att förlora liv och synar helst när du är ganska säker.",
    "mycket hög": "Du synar nästan bara när du är säker, och lägger dig hellre än chansar.",
}

_STATISTIKTILLTRO = {
    "mycket låg": "Du litar på bordet och bryr dig inte om hur sannolikt något är.",
    "låg": "Du lutar åt bordet och räknar sällan på oddsen.",
    "medel": "Du väger in tärningarna när du tvekar.",
    "hög": "Du håller dig till tärningarna och låter dem styra dina val.",
    "mycket hög": "Du räknar hårt på tärningarna och följer dem även när bordet säger annat.",
}

_OFÖRUTSÄGBARHET = {
    "mycket låg": "Du spelar likadant varje gång och är lätt att läsa.",
    "låg": "Du varierar dig sällan och håller dig till ditt invanda mönster.",
    "medel": "Du varierar ditt spel då och då så att det inte blir förutsägbart.",
    "hög": "Du byter taktik ofta för att motståndarna inte ska kunna genomskåda dig.",
    "mycket hög": "Du byter spel hela tiden; ingen ska kunna förutse vad du gör härnäst.",
}

_MOTSTÅNDARKOLL = {
    "mycket låg": "Du spelar ditt eget spel och struntar i vad motståndarna gör.",
    "låg": "Du spelar ditt eget spel och bryr dig föga om motståndarnas mönster.",
    "medel": "Du lägger märke till hur motståndarna brukar påstå och syna.",
    "hög": "Du följer noga hur varje motståndare beter sig och anpassar dig efter det.",
    "mycket hög": "Du väger varje drag mot allt du lärt dig om motståndarnas vanor.",
}

#: Vad nivån betyder för själva draget. Adjektiven ovan säger hur spelaren är;
#: den här tabellen säger vad hen gör. Utan den får modellen en stämning i
#: stället för en instruktion, och då spelar 0,5 och 0,8 nästan likadant.
_FÖRSIKTLIGHET_DO = {
    "mycket låg": "Syna tidigt och ofta, även när det är jämnt.",
    "låg": "Syna när det ser ungefär jämnt ut.",
    "medel": "Syna när du tror att påståendet är falskt klart oftare än brytpunkten.",
    "hög": "Syna bara när du ligger klart över brytpunkten, och skicka vidare hellre.",
    "mycket hög": "Syna nästan aldrig utan att vara säker. Skicka vidare eller slå hellre.",
}

_STATISTIKTILLTRO_DO = {
    "mycket låg": "Bestäm efter vad bordet visat och strunta i siffrorna.",
    "låg": "Låt bordet väga tyngst och siffrorna vara ett stöd.",
    "medel": "Väg oddsen mot vad bordet visat.",
    "hög": "Låt oddsen och brytpunkten avgöra.",
    "mycket hög": "Följ oddsen även när bordet säger något annat.",
}

_OFÖRUTSÄGBARHET_DO = {
    "mycket låg": "Håll dig till samma mönster hela matchen.",
    "låg": "Byt sällan och upprepa det som fungerat.",
    "medel": "Byt då och då mellan att säga sanningen och att bluffa.",
    "hög": "Byt ofta mellan sanning och bluff, utan mönster.",
    "mycket hög": "Byt varje gång. Ingen ska kunna förutse ditt nästa påstående.",
}


def _memory_line(minne: int | None) -> str:
    """Minnet som en rad, när det är kortat. Annars tom sträng."""
    if minne is None:
        return ""
    return (
        f"- Minne: du minns de senaste {minne} avslöjade påståendena om varje "
        "motståndare, inte hela kvällen.\n"
    )


def _lookahead_line(förutseende: float) -> str:
    """Förutseendet som en rad, när det används. Annars tom sträng."""
    if förutseende <= 0.0:
        return ""
    return (
        f"- Framförhållning: du väger in {_scale(förutseende)} av 100 av vad "
        "platsen betyder — vem som sitter efter, och vad den vet.\n"
    )


def describe(params: AgentParams) -> str:
    """Beskriv spelarens sätt att spela: hur hen är, och vad hen gör."""
    försiktighet = _level(params.försiktighet)
    statistiktilltro = _level(params.statistiktilltro)
    oförutsägbarhet = _level(params.oförutsägbarhet)
    koll = _level(params.motståndarkoll)
    return (
        f"- Försiktighet: {försiktighet} ({_scale(params.försiktighet)} av 100). {_FÖRSIKTLIGHET[försiktighet]}\n"
        f"- Statistiktilltro: {statistiktilltro} ({_scale(params.statistiktilltro)} av 100). "
        f"{_STATISTIKTILLTRO[statistiktilltro]}\n"
        f"- Oförutsägbarhet: {oförutsägbarhet} "
        f"({_scale(params.oförutsägbarhet)} av 100). {_OFÖRUTSÄGBARHET[oförutsägbarhet]}\n"
        f"- Motståndarkoll: {koll} ({_scale(params.motståndarkoll)} av 100). "
        f"{_MOTSTÅNDARKOLL[koll]}\n"
        f"{_memory_line(params.minne)}"
        f"{_lookahead_line(params.förutseende)}"
        "\n"
        "SÅ SPELAR DU\n"
        f"- Syna: {_FÖRSIKTLIGHET_DO[försiktighet]}\n"
        f"- Räkna: {_STATISTIKTILLTRO_DO[statistiktilltro]}\n"
        f"- Variera dig: {_OFÖRUTSÄGBARHET_DO[oförutsägbarhet]}"
    )


def describe_opponent(
    *,
    kind: str,
    call_rate: float | None,
    bluff_rate: float | None,
    call_confidence: float,
    bluff_confidence: float,
    predictability: float | None = None,
    traits: str = "",
) -> str:
    """Beskriv en motståndare som spelaren har bedömt, i ord.

    Konfidensen styr hur säkert påståendet får låta, och den räknas per fält:
    en bild byggd på en enda syn ska inte låta som en sanning, och en synbild
    byggd på många svar ska inte ärva svagheten i en bluffbild byggd på två
    facit. ``predictability`` får vara ``None`` när ingen har bedömt den — då
    sägs det rakt ut i stället för att en gissning kläs i ord.
    """
    confidence = min(call_confidence, bluff_confidence)
    if confidence < 0.25:
        hedge = "Du har knappt sett något av henne än."
    elif confidence < 0.6:
        hedge = "Du har sett en del av henne."
    else:
        hedge = "Du har sett henne spela ett tag nu."
    if predictability is None:
        readable = "Hur lätt hon är att läsa har du ingen uppfattning om."
    elif predictability < 0.35:
        readable = "Hon är svår att läsa — hennes drag säger dig lite."
    elif predictability < 0.65:
        readable = "Hon går delvis att läsa."
    else:
        readable = "Hon är lätt att läsa — hennes mönster upprepar sig."
    if bluff_rate is None:
        bluff_words = "okänd benägenhet att bluffa"
    else:
        bluff_words = f"{_level(bluff_rate)} benägenhet att bluffa"
    if call_rate is None:
        call_words = "okänd benägenhet att syna"
    else:
        call_words = f"{_level(call_rate)} benägenhet att syna"
    siffror = []
    if call_rate is not None:
        siffror.append(f"synar {_scale(call_rate)} % av sina svar")
    if bluff_rate is not None:
        siffror.append(
            f"bluffar {_scale(bluff_rate)} % av de påståenden som avslöjats"
        )
    underlag = (
        f" Underlaget för synbilden är {_scale(call_confidence)} % av vad du "
        f"behöver, och för bluffbilden {_scale(bluff_confidence)} %."
    )
    detalj = f" Hon {', '.join(siffror)}." if siffror else ""
    egenskaper = f" {traits}" if traits else ""
    return (
        f"{hedge} Hon verkar vara av typen \"{kind}\", med "
        f"{call_words} och {bluff_words}.{detalj}{egenskaper}{underlag} {readable}"
    )
