"""Motståndarbedömaren: LLM:en tolkar historiken och sätter motståndarprofilen.

Ansvarsfördelningen är medvetet skarp:

- **Sekreteraren** (:class:`~meier.opponents.OpponentTracker`) bokför vad som
  hänt vid bordet — antal påstående, hur många som avslöjats, hur många av dem som var
  bluffar, hur spelaren svarat. Rena siffror, ingen tolkning.
- **Bedömaren** (denna modul) tolkar siffrorna och avgör **helt själv** vad de
  betyder: "den här spelaren bluffar ofta", "den ger upp under press". Det är
  LLM:ens uppgift.

Bedömaren får **aldrig** se motståndarens verkliga parametrar — bara offentligt
observerbart beteende. Det är inte bara en konvention: sammanställningen byggs av
``OpponentTracker``, som per konstruktion bara tar emot offentliga händelser
(se modulens docstring).

Utan LLM räknar sekreterarens aritmetik bilden. Är LLM:en vald gäller den:
svarar den inte går bedömningen inte att lita på, och då avbryts matchen i
stället för att en tyst formel tar över.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from .. import reading
from ..policy import START_BLUFF_LEVEL
from ..llm import LLMClient, LLMError, parse_json_object
from ..opponents import (
    START_CALL_RATE,
    OpponentProfile,
    OpponentTracker,
    _clamp01,
)

#: Kort regeltext så modellen kan tolka siffrorna rätt.
_RULES = (
    "Meier spelas med två tärningar. Tärningarna läses med högsta först (2 och 5 "
    "blir 52). 21 kallas Meier och är högst, 31 lägst. Ordningen är inte "
    "talordning: par slår singlar, så 11, 22, 33, 44, 55 och 66 ligger alla över "
    "65, och 55 är alltså högre än 66. Vid en syn: visar "
    "tärningarna lägre än påståendet förlorar den som påstod ett liv, annars synaren. "
    "Meier kostar dubbelt. Att 'skicka vidare' betyder att man lämnar påståendet "
    "vidare och tar över ansvaret för det."
)

_SYSTEM = (
    "Du är en erfaren Meier-spelare som bedömer dina motståndare. Du får en "
    "sammanställning av vad som offentligt hänt vid bordet och ska avgöra hur en "
    "viss motståndare spelar.\n"
    f"REGLER: {_RULES}\n"
    "Du ser bara offentliga händelser — aldrig motståndarens tärningar eller "
    "dess interna inställningar. Gissa utifrån beteendet.\n"
    "Bedöm på en skala 0–1:\n"
    "  estimated_call: hur ofta motståndaren synar, i andel av sina svar (0–1),\n"
    "    eller null om underlaget inte räcker.\n"
    "  estimated_bluff: hur ofta motståndaren bluffar, i andel av avslöjade\n"
    "    påståenden (0–1), eller null om underlaget inte räcker.\n"
    "  estimated_predictability: hur förutsägbar motståndaren är — alltså hur "
    "väl hennes drag går att förutsäga ur det du sett. Sätt null om underlaget "
    "inte räcker för att säga något; gissa hellre inget än fel.\n"
    "  confidence: hur säker du är, givet hur mycket data som finns. Lite data "
    "ger låg confidence.\n"
    "  type: en kort etikett på svenska, t.ex. 'bluffbenägen', 'försiktig', "
    "'oförutsägbar' eller 'okänd'.\n"
    "\n"
    "Gissa dig sedan till hennes fyra egenskaper, en i taget, 0–1. Sätt null "
    "på den du inte sett något som pekar åt något håll för:\n"
    "  estimated_caution: hur rädd hon är om sina liv. Synar hon ofta och "
    "tidigt är hon orädd (lågt tal); ger hon hellre upp än synar är hon "
    "försiktig (högt tal).\n"
    "  estimated_statistics_trust: hur mycket hon går på oddsen. Följer synarna "
    "påståendets nivå — låga påståenden synas, höga läggs — räknar hon (högt "
    "tal). Synar hon huller om buller, eller alltid, gör hon det inte (lågt).\n"
    "  estimated_unpredictability: hur svår hon är att förutse. Gör hon samma "
    "sak i samma läge är talet lågt; överraskar hon är det högt.\n"
    "  estimated_opponent_profiling: hur mycket hon spelar motståndaren i "
    "stället för korten. Behandlar hon olika spelare olika — synar den kände "
    "bluffaren, lägger sig för den försiktige — är talet högt.\n"
    'Svara med JSON: {"estimated_call": 0.25, "estimated_bluff": 0.4, '
    '"estimated_predictability": 0.5, "estimated_caution": 0.5, '
    '"estimated_statistics_trust": 0.5, "estimated_unpredictability": 0.5, '
    '"estimated_opponent_profiling": 0.5, "type": "...", "confidence": 0.0}'
)


def _optional_rate(value: Any) -> float | None:
    """En andel 0–1, eller ``None`` när modellen inte ville gissa."""
    if value is None:
        return None
    try:
        return _clamp01(float(value))
    except (TypeError, ValueError):
        return None


def _fmt_rate(value: Any) -> str:
    return "–" if value is None else f"{float(value):.2f}"


def _faced(ev: dict) -> str:
    """Vilka påståenden hon svarade på: nivåerna i band, lägst först."""
    band = ev.get("decisions_by_band") or {}
    if not band:
        return "Vad hon svarade på: inget än"

    delar = []
    for i in sorted(band):
        synar = (ev.get("calls_by_band") or {}).get(i, 0)
        delar.append(f"band {i} (0 = lägst): synade {synar} av {band[i]}")
    return "Vad hon svarade på — " + ", ".join(delar)


def _against(ev: dict) -> str:
    """Vem hon mötte, och hur ofta hon synade just den."""
    mot = ev.get("decisions_by_holder") or {}
    if not mot:
        return "Vem hon mötte: ingen än"
    synar = ev.get("calls_by_holder") or {}
    delar = [
        f"{namn}: synade {synar.get(namn, 0)} av {antal}"
        for namn, antal in sorted(mot.items(), key=lambda rad: -rad[1])[:6]
    ]
    return "Vem hon mötte — " + ", ".join(delar)


def _summarise(
    player: str,
    ev: dict,
    *,
    table_reveals: int,
    call_strength: float,
    bluff_strength: float,
) -> str:
    """Gör sekreterarens siffror till en läsbar sammanställning för modellen."""
    variety = ev.get("decision_variety")
    variety_text = (
        "för tunt underlag"
        if variety is None
        else f"{variety:.2f} (0 = alltid samma val, 1 = jämnt fördelat)"
    )
    lines = [
        f"Motståndare: {player}",
        f"Påståenden: {ev['claims_looked']} efter titt, {ev['claims_unlooked']} utan "
        f"titt, {ev['claims_sent_on']} skickade vidare, {ev['claims_full_lap']} efter "
        f"fullt varv",
        f"Avslöjade påståenden (efter syn): {ev['revealed']}",
        f"  efter titt: {ev['revealed_looked']}, utan titt: {ev['revealed_unlooked']}, "
        f"skickade vidare: {ev['revealed_sent_on']}, fullt varv: "
        f"{ev['revealed_full_lap']}",
        f"Därav bluffar: {ev['revealed_bluffs']}",
        f"Bluff-frekvens bland avslöjade (viktad per sort): "
        f"{_fmt_rate(reading.bluff_rate(ev))}",
        f"Svar på påståenden: {ev['decisions']} totalt",
        f"  skickade vidare: {ev['passes']} (frekvens {_fmt_rate(ev['pass_rate'])})",
        f"  slog högre: {ev['raises']}",
        f"  synade: {ev['calls']} (frekvens {_fmt_rate(ev['call_rate'])})",
        f"  synen gick hem: {ev['calls_won']}",
        f"Variation i svaren: {variety_text}",
        "",
        f"JÄMFÖRELSE: en vanlig Meier-spelare synar ungefär "
        f"{START_CALL_RATE:.0%} av gångerna och bluffar i ungefär "
        f"{START_BLUFF_LEVEL:.0%} av de avslöjade påståendena. Talen är till för "
        "att du ska veta vad som är vanligt, inte för att du ska räkna om dem. "
        "Svara med själva andelen (0,7 = sju av tio), inte med en avvikelse.",
        "",
        f"Synar som avgjorts vid bordet hittills (alla spelare): {table_reveals}",
        _faced(ev),
        _against(ev),
        f"Underlag om just hennes svar: {call_strength:.2f} av 1,00 "
        "(0 = inget svar än, 1 = gott om svar)",
        f"Underlag om just hennes facit: {bluff_strength:.2f} av 1,00 "
        "(0 = inget facit än, 1 = gott om facit)",
    ]
    return "\n".join(lines)


def make_reader(
    *,
    weight: float,
    llm: LLMClient | None = None,
    factory: Callable[[], LLMClient] | None = None,
    owner: str = "",
    minne: int | None = None,
) -> "OpponentReader":
    """Bedömaren för en spelare som väger bilden ``weight``.

    Vikten 0 ger en **räknande** bedömare: bilden byggs ändå, men ingen modell
    anropas för en bild som spelaren aldrig tittar i. Regeln bor här och inte
    hos den som bygger spelaren, så att alla vägar ger samma svar — annars får
    samma kryss i gränssnittet olika metod beroende på vilken väg som råkade
    användas.
    """
    if weight <= 0.0:
        return OpponentReader(llm=None, owner=owner, minne=minne)
    if factory is not None:
        llm = factory()
    return OpponentReader(llm=llm, owner=owner, minne=minne)


@dataclass
class OpponentReader:
    """Bygger motståndarprofiler. LLM:en tolkar; sekreteraren levererar underlag.

    ``llm`` är valfri. Utan den används sekreterarens
    aritmetiska profil, så spelet går vidare utan nätverk.

    Bilden räknas bara om vid ett **matchslut**, aldrig mitt i en match. En
    människa kan inte bedöma en motståndare efter ett påstående, och knappt
    efter en omgång; hen får lära känna sina motståndare över längre tid. Under
    matchen spelar bedömaren därför på bilden hen hade med sig in, och en match
    gör som mest ett anrop per motståndare — vid slutet.
    """

    llm: LLMClient | None = None
    #: Bedömarens namn. Bilderna sparas per bedömare i bordets minne.
    owner: str = ""
    #: Anropen räknas, så en serie kan rapportera hur många profiler som byggdes.
    calls: int = field(default=0, init=False)
    #: Hur många avslöjade påståenden bakåt bilden läses. ``None`` = hela serien.
    minne: int | None = None

    @staticmethod
    def _signature(ev: dict) -> tuple:
        """Ändras när nytt bevis tillkommit; annars återanvänds profilen."""
        return (
            ev["revealed"],
            ev["revealed_bluffs"],
            ev["decisions"],
            ev["passes"],
            ev["calls"],
        )

    def assessed(self, tracker: OpponentTracker) -> dict[str, OpponentProfile]:
        """Bilden som gäller nu: den bedömaren gjorde vid förra matchslutet."""
        return tracker.assessed(self.owner)

    def profile(
        self, tracker: OpponentTracker, player: str
    ) -> OpponentProfile | None:
        """Motståndarprofilen för ``player``, som den löd vid förra matchslutet.

        ``None`` betyder att bedömaren inte har någon bild än — då gäller bordets
        egna tal, precis som för en spelare som inte bedömer alls.
        """
        return tracker.assessed(self.owner).get(player)

    def assess(
        self, tracker: OpponentTracker, players: Iterable[str]
    ) -> dict[str, OpponentProfile]:
        """Gör om bilden av ``players``. Anropas **en gång**, när matchen är slut.

        Underlaget är hela matchen. Har det inte ändrats sedan förra
        bedömningen står bilden kvar, utan ett nytt modellanrop: en motståndare
        som slogs ut tidigt får ingen ny bild bara för att matchen spelades
        vidare.
        """
        # Bilden läses genom bedömarens minne: en taktik med ``minne`` ser bara de
        # senaste avslöjandena. Nya bilder skrivs på det riktiga bordet, så att
        # en kort minne inte kastar bort bordets räkning för de andra.
        vy = tracker.windowed(self.minne)
        profiles: dict[str, OpponentProfile] = {}
        for name in players:
            ev = vy.evidence(name)
            signature = self._signature(ev)
            if tracker.assessed_signature(self.owner, name) == signature:
                profiles[name] = tracker.assessed(self.owner)[name]
                continue
            profile = self._ask_llm(name, ev, vy) if self.llm is not None else None
            if profile is None:
                profile = vy.statistical_profile(name)
            tracker.record_assessment(
                self.owner, name, signature=signature, profile=profile
            )
            profiles[name] = profile
        return profiles

    def _ask_llm(self, player: str, ev: dict, tracker: OpponentTracker) -> OpponentProfile | None:
        """Låt LLM:en tolka sammanställningen.

        ``None`` betyder att det inte fanns något att tolka, och då räknar
        sekreteraren bilden. Går anropet inte igenom kastas felet vidare:
        LLM:en är vald, och en tyst formel i stället för modellens svar skulle
        se ut som en bedömning utan att vara det.
        """
        if not tracker_has_evidence(ev):
            # Inget att tolka: låt sekreteraren svara (bordet).
            return None
        table_reveals = tracker.reveal_count()
        raw = self.llm.complete(
            _SYSTEM,
            _summarise(
                player,
                ev,
                table_reveals=table_reveals,
                call_strength=tracker.call_confidence(player),
                bluff_strength=tracker.bluff_confidence(player),
            ),
            json_mode=True,
        )
        data = parse_json_object(raw)
        if not data:
            raise LLMError(f"Bedömningen av {player} gav inget svar som gick att tolka")
        self.calls += 1
        # LLM:en får säga hur säker den är på sin tolkning. Men underlaget sätter
        # ett **tak** per fält: en bild byggd på en enda syn får inte räknas som
        # säker, hur tvärsäker modellen än är. Taket räknas ur **spelarens** egna
        # iakttagelser — hennes svar för synbilden, hennes facit för bluffbilden —
        # inte ur bordets total, som säger hur mycket bordet vet.
        asked = _clamp01(data.get("confidence", 0.0))
        estimated = data.get("estimated_predictability")
        return OpponentProfile(
            call_rate=_optional_rate(data.get("estimated_call")),
            bluff_rate=_optional_rate(data.get("estimated_bluff")),
            # Saknar modellen åsikt om förutsägbarheten lämnas fältet tomt.
            # Ett påhittat 0,5 skulle läsas som "ganska förutsägbar".
            predictability=None if estimated is None else _clamp01(estimated),
            guessed=_guessed(data),
            kind=str(data.get("type") or "okänd")[:32],
            call_confidence=min(asked, tracker.call_confidence(player)),
            bluff_confidence=min(asked, tracker.bluff_confidence(player)),
            source="llm",
        )


#: Modellens fält för de fyra egenskaperna.
_GUESS_FIELDS = {
    "caution": "estimated_caution",
    "statistics_trust": "estimated_statistics_trust",
    "unpredictability": "estimated_unpredictability",
    "opponent_profiling": "estimated_opponent_profiling",
}


def _guessed(data: dict) -> dict[str, float]:
    """Modellens gissningar om egenskaperna, en i taget. Tomma utelämnas."""
    gissat: dict[str, float] = {}
    for trait, field in _GUESS_FIELDS.items():
        value = _optional_rate(data.get(field))
        if value is not None:
            gissat[trait] = value
    return gissat


def tracker_has_evidence(ev: dict) -> bool:
    """Finns något alls att tolka i sammanställningen?"""
    return (ev["revealed"] > 0) or (ev["decisions"] > 0)
