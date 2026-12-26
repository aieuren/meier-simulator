"""Motståndarmodell för Meier — läckagefri per konstruktion.

Agenten får bara använda information som var **offentlig vid beslutstillfället**.
Den här modulen är byggd så att det inte går att bryta mot den regeln av misstag:
``OpponentTracker`` tar emot enbart offentliga observationer, och de faktiska
tärningarna kommer in **bara** via :meth:`OpponentTracker.reveal`, som motorn
anropar *efter* att en syn avgjorts.

Varför det spelar roll: ``session.py`` loggar ``shown`` (de faktiska tärningarna)
för varje påstående. Bygger man profilen ur hela loggen läcker framtiden in i nuet —
agenten "vet" då att ett påstående *var* en bluff, fast ingen kunde veta det än. Det
gör resultaten ogiltiga. Här kan det inte hända.

En bluff kan alltså bara räknas **efter** att omgången avslöjats genom en syn.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

from . import reading, rules
from .policy import CALL_ODDS, START_BLUFF_LEVEL

#: Styrka på förhandstron. Med ``alpha`` "låtsas" vi ha sett ``alpha`` påstående som
#: betett sig som den globala tron. Högre värde = trögare inlärning.
PRIOR_STRENGTH = 4.0

#: Sätten ett påstående kan komma till. Sekreteraren räknar dem var för sig och
#: lägger ingen vikt vid dem; hur tungt ett slag väger är bedömarens sak.
CLAIM_KINDS = ("looked", "unlooked", "sent_on", "full_lap")

#: Hur många avslöjade påståenden per spelare bordet håller i minnet. Bara en
#: gräns för minnesbruket; en taktik som frågar efter fler får allt som finns.
MAX_RECENT_REVEALS = 400


def _bump_level(table: dict[int, dict[str, int]], level: int, kind: str) -> None:
    row = table.setdefault(level, {})
    row[kind] = row.get(kind, 0) + 1

#: Minsta antal svar innan :meth:`OpponentTracker.decision_variety` säger något.
#: Med färre blir entropin ren slump och skulle se ut som en bedömning.
VARIETY_MIN_DECISIONS = 4

#: De fyra egenskaper en spelare kan gissa sig till om en motståndare. Samma
#: fyra som en spelare själv har — det är dem man försöker läsa av.
TRAITS = ("caution", "statistics_trust", "unpredictability", "opponent_profiling")

#: Minsta antal svar i en grupp innan en gissning bygger på den. En människa
#: drar inga slutsatser av att ha sett en syn; två säger något, ett säger inget.
GUESS_MIN_DECISIONS = 2

#: Minsta antal gånger en spelare mött samma motståndare innan hennes synar mot
#: just den räknas som ett spår av profilering.
GUESS_MIN_MEETINGS = 3

#: Utgångsvärdet för hur ofta en spelare synar, innan bordet visat något.
#: Ansatt, inte mätt: en av fyra svar. Används av
#: :meth:`OpponentTracker.call_ratio` som nämnare när en spelares synfrekvens
#: mäts relativt bordet.
START_CALL_RATE = 0.25

#: Utgångsvärdet för hur jämnt en spelare fördelar sina svar, innan bordet visat
#: något. Ansatt, inte mätt: tre fjärdedelar av den normerade entropin. Används av
#: :meth:`OpponentTracker.predictability_from_variety` som mittpunkt: en spelare
#: på den nivån är varken lätt eller svår att läsa.
START_VARIETY = 0.75

#: Hur många synar (facit) bordet behöver innan underlaget räknas som starkt.
#: Används av :meth:`OpponentTracker.evidence_strength`, som beskriver hur mycket
#: bordet vet: en bild byggd på en enda syn ska inte väga som en på tjugo.
REVEAL_HALF_LIFE = 3.0

#: Hur många av bordets egna facit som väger mot spelarens i en skattning.
#: Partiell pooling: spelarens egen räkning tar över gradvis, aldrig tvärt. Med
#: ``n`` egna facit väger de ``n / (n + POOL_STRENGTH)`` av talet. Samma vikt är
#: konfidensen, så "hur mycket jag vet om henne" och "hur mycket hennes tal får
#: flytta tron" är samma sak och kan inte glida isär.
POOL_STRENGTH = 6.0

#: Påståendenivåerna i fyra band, som rangintervall (0 = Meier, 20 = 31).
#: Ett enskilt påstående får för få facit per spelare för att bära en egen
#: skattning; bandet gör det, för nivåerna i ett band ligger nära varandra i
#: rang och spelaren möter dem under likartade förhållanden.
LEVEL_BANDS = ((15, 20), (10, 14), (5, 9), (0, 4))


#: Banden där påståendet är så starkt att tärningarna säger "falskt".
STRONG_BANDS = (2, 3)


def dice_call_rate(bands: tuple[int, ...]) -> float:
    """Hur ofta tärningarna säger att ett påstående i banden är falskt.

    Det är den synfrekvens en spelare som bara går på tärningarna skulle ha,
    alltså måttet som en gissning om statistiktilltro mäts mot.
    """
    chanser = [odds.p_win for claim, odds in CALL_ODDS.items() if level_band(claim) in bands]
    return sum(chanser) / len(chanser)


def level_band(claim: int) -> int:
    """Bandet ett påstående hör till, 0 (lägst) till 3 (högst).

    Bandet räknas ur påståendets **rang**, inte ur dess siffror: 21 är högst och
    31 lägst, så talordningen säger ingenting om hur högt ett påstående ligger.
    """
    r = rules.rank(claim)
    for band, (low, high) in enumerate(LEVEL_BANDS):
        if low <= r <= high:
            return band
    raise ValueError(f"{claim} ligger utanför bandindelningen")


def _band_claims(claim: int) -> tuple[int, ...]:
    """Alla påståenden som hör till samma band som ``claim``."""
    band = level_band(claim)
    return tuple(c for c in CALL_ODDS if level_band(c) == band)


def _pooled_weight(n: float) -> float:
    """Hur stor del av ett tal som är spelarens eget: ``n / (n + POOL_STRENGTH)``."""
    return n / (n + POOL_STRENGTH) if n > 0 else 0.0


@dataclass(frozen=True)
class OpponentProfile:
    """En agents **uppskattning** av en annan spelare.

    Detta är en gissning byggd ur offentligt observerbart beteende — aldrig ur
    motståndarens verkliga parametrar. Varje tal ligger mellan 0 och 1.

    ``call_rate``  – hur ofta motståndaren synar, i andel av sina svar.
                     ``None`` betyder att underlaget saknas.
    ``bluff_rate`` – hur ofta motståndaren bluffar, i andel av avslöjade
                     påståenden. ``None`` betyder att underlaget saknas.
    ``bluff_by_band`` – samma frekvens, men per påståendeband (0 = lägst).
                     Band som saknas i tabellen är inte bedömda: där gäller
                     ``bluff_rate``. Ett påstående är för tunt underlag för en
                     egen skattning; bandet är det inte.
    ``predictability`` – hur förutsägbar motståndaren är, eller ``None`` när
                         ingen har bedömt det. ``None`` betyder **inte** "medel":
                         det betyder att värdet saknas, och då ska beskrivningen
                         säga det i stället för att hitta på en egenskap.
    ``kind``           – kort etikett, t.ex. "bluffbenägen" eller "försiktig".
    ``guessed``        – gissningar om motståndarens fyra egenskaper, nycklade
                         med :data:`TRAITS` (``caution``, ``statistics_trust``,
                         ``unpredictability``, ``opponent_profiling``). Detta är
                         bedömarens **tro** om henne, inte uppmätta tal: en
                         människa läser av en motståndare en egenskap i taget.
                         En egenskap som saknas i tabellen är inte bedömd.
    ``call_confidence``  – hur mycket av synbilden som är spelarens egna svar.
    ``bluff_confidence`` – hur mycket av bluffbilden som är spelarens egna facit.
                         Konfidensen räknas **per fält och per spelare**: en bild
                         byggd på två facit är svag även om bordet synat mycket.
    ``source``         – varifrån profilen kommer: ``"llm"``, ``"statistik"``
                         (sekreterarens sammanställning utan LLM) eller
                         ``"bordet"`` (ingen data alls).
    """

    call_rate: float | None = None
    bluff_rate: float | None = None
    bluff_by_band: dict[int, float] = field(default_factory=dict)
    guessed: dict[str, float] = field(default_factory=dict)
    predictability: float | None = None
    kind: str = "okänd"
    call_confidence: float = 0.0
    bluff_confidence: float = 0.0
    source: str = "bordet"

    def __post_init__(self) -> None:
        object.__setattr__(self, "call_confidence", _clamp01(self.call_confidence))
        object.__setattr__(self, "bluff_confidence", _clamp01(self.bluff_confidence))
        for name in ("call_rate", "bluff_rate", "predictability"):
            object.__setattr__(self, name, _optional_clamp(getattr(self, name)))
        band = {
            int(band): _clamp01(rate)
            for band, rate in (self.bluff_by_band or {}).items()
            if _optional_clamp(rate) is not None
        }
        object.__setattr__(self, "bluff_by_band", band)
        gissat = {
            trait: _clamp01(rate)
            for trait, rate in (self.guessed or {}).items()
            if trait in TRAITS and _optional_clamp(rate) is not None
        }
        object.__setattr__(self, "guessed", gissat)

    def to_dict(self) -> dict:
        return {
            "call_rate": None if self.call_rate is None else round(self.call_rate, 3),
            "bluff_rate": None if self.bluff_rate is None else round(self.bluff_rate, 3),
            "bluff_by_band": {
                band: round(rate, 3) for band, rate in sorted(self.bluff_by_band.items())
            },
            "guessed": {
                trait: round(rate, 3)
                for trait, rate in self.guessed.items()
                if trait in TRAITS
            },
            "predictability": (
                None
                if self.predictability is None
                else round(self.predictability, 3)
            ),
            "kind": self.kind,
            "call_confidence": round(self.call_confidence, 3),
            "bluff_confidence": round(self.bluff_confidence, 3),
            "source": self.source,
        }

    def describe_traits(self) -> str:
        """De gissade egenskaperna i ord, med talen i parentes.

        En människa säger "hon är feg och räknar mycket", inte "bluff 34 %".
        Raden är det spelaren får läsa om motståndaren, och den tar egenskaperna
        i samma ordning som de gissas: försiktighet, statistiktilltro,
        oförutsägbarhet, motståndarprofilering. Tom sträng när inget är gissat.
        """
        if not self.guessed:
            return ""
        ord = {
            "caution": _caution_words,
            "statistics_trust": _statistics_trust_words,
            "unpredictability": _unpredictability_words,
            "opponent_profiling": _profiling_words,
        }
        satser = [
            f"{ord[trait](self.guessed[trait])} ({trait_sv(trait)} "
            f"{pct(self.guessed[trait])})"
            for trait in TRAITS
            if trait in self.guessed
        ]
        if len(satser) == 1:
            text = satser[0]
        else:
            text = ", ".join(satser[:-1]) + " och " + satser[-1]
        return f"Hon {text}."

    def describe(self) -> str:
        """Motståndarbilden i klartext, med siffrorna i parentes.

        Tanken är att en människa ska kunna läsa vad agenten *tror* om en
        motståndare utan att tolka råa tal. Siffrorna står kvar i parentesen så
        att beskrivningen går att kontrollera.

        Ett värde som inte är satt skrivs som **inte bedömd** i stället för som
        ett neutralt tal. Annars ser en gissning på 0,5 ut som en iakttagelse.
        """
        if self.source == "bordet":
            return (
                "Ingen bild än — spelaren har inte sett tillräckligt av den här "
                "motståndaren."
            )
        if self.predictability is None:
            predict_words = "vars förutsägbarhet inte är bedömd"
            predict_numbers = "förutsägbarhet ej bedömd"
        else:
            predict_words = _predict_words(self.predictability)
            predict_numbers = f"förutsägbarhet {pct(self.predictability)}"
        if self.bluff_rate is None:
            bluff_words = "vars blufffrekvens inte är bedömd"
            bluff_numbers = "bluff okänd"
        else:
            bluff_words = _bluff_words(self.bluff_rate)
            bluff_numbers = f"bluff {pct(self.bluff_rate)}"
        if self.call_rate is None:
            call_words = "vars synfrekvens inte är bedömd"
            call_numbers = "syn okänd"
        else:
            call_words = _call_words(self.call_rate)
            call_numbers = f"syn {pct(self.call_rate)}"
        body = (
            f"{bluff_words} ({bluff_numbers}, "
            f"{_confidence_words(self.bluff_confidence)}), {call_words} "
            f"({call_numbers}, {_confidence_words(self.call_confidence)}) och "
            f"{predict_words} ({predict_numbers}, "
            f"{_confidence_words(self.call_confidence)})."
        )
        if self.kind == "okänd":
            # Utan etikett blir "Okänd:" bara en tom rubrik.
            return body[0].upper() + body[1:]
        return f"{self.kind.capitalize()}: {body}"


def pct(value: float) -> str:
    """Ett tal 0–1 som procenttext, för läsbara beskrivningar."""
    return f"{round(value * 100)} %"


def describe_params(
    caution: float,
    statistics_trust: float,
    unpredictability: float,
    opponent_profiling: float,
) -> str:
    """En spelares **egna profil** i klartext, med siffrorna i parentes.

    Används i spelarlistan. Detta är spelarens kända inställning, till skillnad
    från :meth:`OpponentProfile.describe`, som är en *gissning* om någon annan.
    """
    if opponent_profiling <= 0.0:
        reading_words = "bedömer men använder det inte"
    elif opponent_profiling < 0.35:
        reading_words = "bedömer motståndarna lite"
    elif opponent_profiling < 0.6:
        reading_words = "bedömer motståndarna"
    else:
        reading_words = "bedömer motståndarna noga"
    return (
        f"{_caution_words(caution).capitalize()}, "
        f"{_statistics_trust_words(statistics_trust)} och "
        f"{_unpredictability_words(unpredictability)}; {reading_words} "
        f"(försiktighet {pct(caution)}, statistiktilltro {pct(statistics_trust)}, "
        f"oförutsägbarhet {pct(unpredictability)}, motståndarprofilering {pct(opponent_profiling)})."
    )


def _caution_words(caution: float) -> str:
    if caution < 0.25:
        return "tar stora risker"
    if caution < 0.45:
        return "tar gärna chanser"
    if caution < 0.6:
        return "väger risk mot vinst"
    if caution < 0.75:
        return "undviker risk"
    return "undviker risk nästan alltid"


def _statistics_trust_words(statistics_trust: float) -> str:
    if statistics_trust < 0.25:
        return "spelar på känsla"
    if statistics_trust < 0.45:
        return "lutar åt känslan"
    if statistics_trust < 0.6:
        return "väger in sannolikheter"
    if statistics_trust < 0.75:
        return "håller sig till sannolikheterna"
    return "räknar hårt på sannolikheterna"


def _unpredictability_words(unpredictability: float) -> str:
    if unpredictability < 0.25:
        return "spelar förutsägbart"
    if unpredictability < 0.45:
        return "varierar sig lite"
    if unpredictability < 0.6:
        return "varierar sitt spel"
    if unpredictability < 0.75:
        return "är svår att läsa"
    return "byter spel hela tiden"


def _profiling_words(opponent_profiling: float) -> str:
    if opponent_profiling < 0.25:
        return "spelar mest mot korten"
    if opponent_profiling < 0.45:
        return "tar viss hänsyn till motståndaren"
    if opponent_profiling < 0.6:
        return "väger in vem hon möter"
    if opponent_profiling < 0.75:
        return "spelar mycket mot motståndaren"
    return "spelar nästan bara mot motståndaren"


def trait_sv(trait: str) -> str:
    """Egenskapens svenska namn, för texter som ska läsas av människor."""
    return {
        "caution": "försiktighet",
        "statistics_trust": "statistiktilltro",
        "unpredictability": "oförutsägbarhet",
        "opponent_profiling": "motståndarprofilering",
    }[trait]


def _call_words(call_rate: float) -> str:
    if call_rate < 0.1:
        return "synar nästan aldrig"
    if call_rate < 0.2:
        return "synar sällan"
    if call_rate < 0.3:
        return "synar som folk mest"
    if call_rate < 0.45:
        return "synar ofta"
    return "synar nästan alltid"


def _bluff_words(bluff_rate: float) -> str:
    if bluff_rate < 0.2:
        return "bluffar nästan aldrig"
    if bluff_rate < 0.35:
        return "bluffar sparsamt"
    if bluff_rate < 0.5:
        return "bluffar som folk mest"
    if bluff_rate < 0.65:
        return "bluffar ofta"
    return "bluffar nästan jämt"


def _predict_words(predictability: float) -> str:
    if predictability < 0.35:
        return "är svår att läsa"
    if predictability < 0.65:
        return "är ganska förutsägbar"
    return "är mycket förutsägbar"


def _confidence_words(confidence: float) -> str:
    if confidence < 0.25:
        return "litet underlag"
    if confidence < 0.6:
        return "måttligt underlag"
    return "gott underlag"


def _optional_clamp(value) -> float | None:
    """Klämm ett tal till [0, 1]; skräp och ``None`` blir ``None``.

    Till skillnad från :func:`_clamp01` hittar den inte på ett mittenvärde: ett
    värde som saknas ska synas som saknat.
    """
    if value is None:
        return None
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    if x != x:
        return None
    return 0.0 if x < 0.0 else 1.0 if x > 1.0 else x


def _clamp01(value: float) -> float:
    """Klämm ett tal till [0, 1]; tål skräp från en LLM."""
    try:
        x = float(value)
    except (TypeError, ValueError):
        return 0.5
    if x != x:  # NaN
        return 0.5
    return 0.0 if x < 0.0 else 1.0 if x > 1.0 else x


@dataclass
class OpponentStats:
    """Vad vi vet om en motståndare, allt ur offentlig information.

    ``claims_looked``      – påståenden efter egen titt.
    ``claims_unlooked``    – påståenden efter eget slag utan titt.
    ``claims_sent_on``     – påståenden skickade vidare utan titt.
    ``claims_full_lap``  – påståenden efter ett fullt varv, när höjning krävs.
    ``revealed_<sort>``    – hur många påståenden av sorten som avslöjats genom en syn.
    ``bluffs_<sort>``      – hur många av dem som var bluffar.
    ``revealed_by_level``  – samma räkning, delad per påståendenivå och sort.
    ``bluffs_by_level``    – bluffarna per nivå och sort.
    ``decisions``          – antal svar mot ett påstående (slå/skicka/syna).
    ``passes``             – hur ofta spelaren skickade vidare (ger upp under press).
    ``raises``             – hur ofta spelaren slog (pressade tillbaka).
    ``calls``              – hur ofta spelaren synade.
    ``calls_won``          – hur ofta synen gick hem.
    """

    claims_looked: int = 0
    claims_unlooked: int = 0
    claims_sent_on: int = 0
    claims_full_lap: int = 0
    revealed_looked: int = 0
    revealed_unlooked: int = 0
    revealed_sent_on: int = 0
    revealed_full_lap: int = 0
    bluffs_looked: int = 0
    bluffs_unlooked: int = 0
    bluffs_sent_on: int = 0
    bluffs_full_lap: int = 0
    revealed_by_level: dict[int, dict[str, int]] = field(default_factory=dict)
    bluffs_by_level: dict[int, dict[str, int]] = field(default_factory=dict)
    decisions: int = 0
    passes: int = 0
    raises: int = 0
    calls: int = 0
    calls_won: int = 0
    decisions_by_band: dict[int, int] = field(default_factory=dict)
    calls_by_band: dict[int, int] = field(default_factory=dict)
    decisions_by_holder: dict[str, int] = field(default_factory=dict)
    calls_by_holder: dict[str, int] = field(default_factory=dict)
    #: Facit i ordning: ``(påstående, sort, var bluff)``. Bara de senaste
    #: ``MAX_RECENT_REVEALS`` sparas, och bara för att kunna korta minnet.
    recent: list[tuple[int, str, bool]] = field(default_factory=list)

    def revealed_by_kind(self) -> dict[str, int]:
        return {kind: getattr(self, f"revealed_{kind}") for kind in CLAIM_KINDS}

    def bluffs_by_kind(self) -> dict[str, int]:
        return {kind: getattr(self, f"bluffs_{kind}") for kind in CLAIM_KINDS}

    def windowed(self, minne: int) -> "OpponentStats":
        """Samma spelare, men bara de senaste ``minne`` avslöjandena i facit.

        Påståenden, svar och synutfall räknas fortfarande över hela serien: de är
        bordets offentliga räkning, inte en tolkning av hur ärlig spelaren är.
        Fönstret gäller facit, alltså det bilden av spelarens bluffbenägenhet
        byggs ur.
        """
        if len(self.recent) <= minne:
            return self
        ut = replace(self, recent=list(self.recent[-minne:]))
        for kind in CLAIM_KINDS:
            setattr(ut, f"revealed_{kind}", 0)
            setattr(ut, f"bluffs_{kind}", 0)
        ut.revealed_by_level = {}
        ut.bluffs_by_level = {}
        for claim, kind, was_bluff in ut.recent:
            setattr(ut, f"revealed_{kind}", getattr(ut, f"revealed_{kind}") + 1)
            if was_bluff:
                setattr(ut, f"bluffs_{kind}", getattr(ut, f"bluffs_{kind}") + 1)
            _bump_level(ut.revealed_by_level, claim, kind)
            if was_bluff:
                _bump_level(ut.bluffs_by_level, claim, kind)
        return ut

    @property
    def revealed_total(self) -> int:
        return sum(self.revealed_by_kind().values())

    @property
    def bluffs_total(self) -> int:
        return sum(self.bluffs_by_kind().values())

    def to_dict(self) -> dict:
        return {
            "claims_looked": self.claims_looked,
            "claims_unlooked": self.claims_unlooked,
            "claims_sent_on": self.claims_sent_on,
            "claims_full_lap": self.claims_full_lap,
            "revealed_looked": self.revealed_looked,
            "revealed_unlooked": self.revealed_unlooked,
            "revealed_sent_on": self.revealed_sent_on,
            "revealed_full_lap": self.revealed_full_lap,
            "bluffs_looked": self.bluffs_looked,
            "bluffs_unlooked": self.bluffs_unlooked,
            "bluffs_sent_on": self.bluffs_sent_on,
            "bluffs_full_lap": self.bluffs_full_lap,
            "revealed_by_level": self.revealed_by_level,
            "bluffs_by_level": self.bluffs_by_level,
            "decisions": self.decisions,
            "passes": self.passes,
            "raises": self.raises,
            "calls": self.calls,
            "calls_won": self.calls_won,
            "decisions_by_band": self.decisions_by_band,
            "calls_by_band": self.calls_by_band,
            "decisions_by_holder": self.decisions_by_holder,
            "calls_by_holder": self.calls_by_holder,
        }


@dataclass
class OpponentTracker:
    """Bygger motståndarprofiler ur enbart offentlig information.

    Anropas av motorn i takt med att händelser blir offentliga:

    - :meth:`observe_claim` när en spelare säger ett påstående (offentligt direkt).
    - :meth:`observe_decision` när en spelare svarar på ett påstående (offentligt direkt).
    - :meth:`reveal` **endast efter** att en syn avgjorts, med facit.

    Ingen metod tar emot dolda tärningar eller framtida drag.
    """

    prior_q: float = START_BLUFF_LEVEL
    prior_strength: float = PRIOR_STRENGTH
    stats: dict[str, OpponentStats] = field(default_factory=dict)
    #: Vad varje bedömare kom fram till vid förra matchslutet:
    #: bedömare → motståndare → (underlagets signatur, profil). Bilden räknas bara
    #: om när en match är slut, så det här är bordets minne av bilderna. Med
    #: ``memory`` följer den med mellan matcherna; annars börjar varje match utan.
    assessments: dict[str, dict[str, tuple[tuple, OpponentProfile]]] = field(
        default_factory=dict
    )

    def _bucket(self, player: str) -> OpponentStats:
        return self.stats.setdefault(player, OpponentStats())

    def windowed(self, minne: int | None) -> "OpponentTracker":
        """En vy av bordet som bara minns de senaste ``minne`` avslöjandena.

        ``None`` ger bordet självt, alltså hela serien. Vyn används bara för att
        hämta underlag; nya bilder skrivs på det riktiga bordet, inte på vyn.
        """
        if minne is None:
            return self
        return replace(
            self, stats={n: b.windowed(minne) for n, b in self.stats.items()}
        )

    # -- Bilderna, en per bedömare och matchslut ---------------------------
    def assessed(self, reader: str) -> dict[str, OpponentProfile]:
        """Bilderna ``reader`` hade med sig in i matchen."""
        return {
            name: profile
            for name, (_, profile) in self.assessments.get(reader, {}).items()
        }

    def assessed_signature(self, reader: str, opponent: str) -> tuple | None:
        """Underlaget bilden byggdes på, eller ``None`` om ingen bild finns."""
        row = self.assessments.get(reader, {}).get(opponent)
        return None if row is None else row[0]

    def record_assessment(
        self, reader: str, opponent: str, *, signature: tuple, profile: OpponentProfile
    ) -> None:
        """Spara bilden från ett matchslut. Den gäller hela nästa match."""
        self.assessments.setdefault(reader, {})[opponent] = (signature, profile)

    # -- Offentliga observationer ---------------------------------------
    def observe_claim(self, player: str, *, kind: str) -> None:
        """En spelare säger ett påstående. Alla räknas, var för sig.

        ``kind`` är ett av :data:`CLAIM_KINDS`. Sekreteraren räknar sorterna och
        lägger ingen vikt vid dem; vad ett slag väger är bedömarens tolkning.
        """
        if kind not in CLAIM_KINDS:
            raise ValueError(f"okänd påståendetyp: {kind}")
        bucket = self._bucket(player)
        field = f"claims_{kind}"
        setattr(bucket, field, getattr(bucket, field) + 1)

    def observe_decision(
        self,
        player: str,
        action: str,
        *,
        claim: int | None = None,
        holder: str | None = None,
    ) -> None:
        """En spelare svarar på ett påstående: ``slå``, ``skicka`` eller ``syna``.

        ``claim`` är påståendet hon svarade på och ``holder`` den som bar det.
        Båda är offentliga. De sparas för att en bedömare ska kunna se **vad**
        hon svarade på, inte bara hur ofta: en spelare som synar låga påståenden
        och lägger sig för höga räknar, och en som behandlar en motståndare
        annorlunda än en annan profilerar.
        """
        bucket = self._bucket(player)
        bucket.decisions += 1
        if claim is not None:
            band = level_band(claim)
            bucket.decisions_by_band[band] = bucket.decisions_by_band.get(band, 0) + 1
        if holder is not None:
            bucket.decisions_by_holder[holder] = (
                bucket.decisions_by_holder.get(holder, 0) + 1
            )
        if action == "skicka":
            bucket.passes += 1
        elif action == "slå":
            bucket.raises += 1
        elif action == "syna":
            bucket.calls += 1
            if claim is not None:
                band = level_band(claim)
                bucket.calls_by_band[band] = bucket.calls_by_band.get(band, 0) + 1
            if holder is not None:
                bucket.calls_by_holder[holder] = (
                    bucket.calls_by_holder.get(holder, 0) + 1
                )

    @staticmethod
    def _bump_level(table: dict[int, dict[str, int]], level: int, kind: str) -> None:
        _bump_level(table, level, kind)

    def reveal(self, player: str, *, was_bluff: bool, kind: str, claim: int) -> None:
        """Facit efter en syn: var spelarens påstående en bluff?

        Anropas **bara** när tärningarna redan är avslöjade och omgången är avgjord.
        Attribueras till den som *bar* påståendet, alltså den som förlorar livet om
        det fälls — även när påståendet skickats vidare.

        Alla sorter räknas, och samma facit bokförs per påståendenivå. Det är ur
        den räkningen formen över nivåerna kan läras, i stället för att mätas i
        förväg. Hur tungt varje sort väger är bedömarens sak, se
        :data:`meier.reading.REVEAL_WEIGHTS`.
        """
        if kind not in CLAIM_KINDS:
            raise ValueError(f"okänd påståendetyp: {kind}")
        bucket = self._bucket(player)
        field = f"revealed_{kind}"
        setattr(bucket, field, getattr(bucket, field) + 1)
        if was_bluff:
            bluff_field = f"bluffs_{kind}"
            setattr(bucket, bluff_field, getattr(bucket, bluff_field) + 1)
        self._bump_level(bucket.revealed_by_level, claim, kind)
        if was_bluff:
            self._bump_level(bucket.bluffs_by_level, claim, kind)
        bucket.recent.append((claim, kind, was_bluff))
        if len(bucket.recent) > MAX_RECENT_REVEALS:
            del bucket.recent[0]

    def record_call_outcome(self, caller: str, *, won: bool) -> None:
        """Facit för en syn: vann den som synade? Attribueras till synaren."""
        bucket = self._bucket(caller)
        if won:
            bucket.calls_won += 1

    # -- Uppskattningar --------------------------------------------------
    def bluff_estimate(self, player: str) -> float:
        """Skattad bluff-frekvens för spelaren, eller den globala tron.

        Använder bara påstående som **avslöjats** genom en syn. Frivilliga påstående (där
        spelaren såg tärningarna) väger tyngst; slag utan att titta väger hälften så
        mycket, eftersom spelaren då inte lovade något den kunde se. Finns inga
        avslöjade påståenden är svaret den globala frekvensen — agenten vet inget än.
        """
        weighted = reading.weighted_reveals(self.evidence(player))
        if weighted.count == 0:
            return self.table_bluff_rate()
        n = weighted.count + self.prior_strength
        hits = weighted.bluffs + self.prior_strength * self.prior_q
        return hits / n

    def _kind_totals(self) -> tuple[dict, dict]:
        revealed: dict[str, int] = {}
        bluffs: dict[str, int] = {}
        for bucket in self.stats.values():
            for kind in CLAIM_KINDS:
                revealed[kind] = revealed.get(kind, 0) + getattr(
                    bucket, f"revealed_{kind}"
                )
                bluffs[kind] = bluffs.get(kind, 0) + getattr(bucket, f"bluffs_{kind}")
        return revealed, bluffs

    def table_bluff_rate(self) -> float:
        """Bordets nivå: bluff-frekvensen över alla avslöjade påståenden.

        Utgångsvärdet väger som ``prior_strength`` avslöjanden, så bordet har en
        nivå redan innan något avslöjats.
        """
        revealed, bluffs = self._kind_totals()
        weighted = reading.weighted_totals(revealed, bluffs)
        n = weighted.count + self.prior_strength
        return (weighted.bluffs + self.prior_strength * START_BLUFF_LEVEL) / n

    def table_call_rate(self) -> float:
        """Bordets nivå för synfrekvensen, ur bordets egna svar."""
        calls = sum(b.calls for b in self.stats.values())
        decisions = sum(b.decisions for b in self.stats.values())
        if decisions == 0:
            return START_CALL_RATE
        return calls / decisions

    def level_bluff_rate(self, claim: int) -> float:
        """Bordets bluff-frekvens på en påståendenivå.

        Förhandstron är tärningarna: innan något avslöjats är tron hur ofta
        tärningarna inte når upp till påståendet (se
        :meth:`meier.policy.BasePolicy.belief`). Den väger som
        ``prior_strength`` avslöjanden, och bordets egna facit på nivån tar
        över gradvis.
        """
        count = 0.0
        hits = 0.0
        for bucket in self.stats.values():
            weighted = reading.weighted_level_counts(
                bucket.revealed_by_level, bucket.bluffs_by_level, claim
            )
            count += weighted.count
            hits += weighted.bluffs
        n = count + self.prior_strength
        return (hits + self.prior_strength * CALL_ODDS[claim].p_win) / n

    def _band_weighted(
        self, claim: int, player: str | None = None
    ) -> reading.Weighted:
        """Vägt facit i påståendets band, för en spelare eller för hela bordet."""
        if player is None:
            buckets: tuple[OpponentStats, ...] = tuple(self.stats.values())
        else:
            bucket = self.stats.get(player)
            buckets = () if bucket is None else (bucket,)
        count = 0.0
        hits = 0.0
        for level in _band_claims(claim):
            for bucket in buckets:
                weighted = reading.weighted_level_counts(
                    bucket.revealed_by_level, bucket.bluffs_by_level, level
                )
                count += weighted.count
                hits += weighted.bluffs
        return reading.Weighted(count, hits)

    def _band_prior(self, claim: int) -> float:
        """Tärningarnas svar för bandet: hur ofta de inte når upp till påståendena."""
        levels = _band_claims(claim)
        return sum(CALL_ODDS[level].p_win for level in levels) / len(levels)

    def band_bluff_rate(self, claim: int) -> float:
        """Bordets bluff-frekvens i påståendebandet.

        Samma konstruktion som :meth:`level_bluff_rate`, men över bandet i
        stället för den enskilda nivån. Nivån får för få facit för att bära ett
        eget tal; bandet får det, och tärningarna väger som ``prior_strength``
        tills bordet fyllt på.
        """
        weighted = self._band_weighted(claim)
        n = weighted.count + self.prior_strength
        return (
            weighted.bluffs + self.prior_strength * self._band_prior(claim)
        ) / n

    def player_bluff_rate(self, player: str, claim: int) -> float:
        """Spelarens bluff-frekvens i bandet, poolad mot bordets tal för bandet.

        Partiell pooling: spelarens egna facit väger tyngre ju fler de är, men
        dras alltid mot bordets erfarenhet av samma band. Har hon inga facit i
        bandet blir svaret exakt bordets tal, så en tunn bild kan inte flytta
        tron — och ju fler facit hon får, desto mer får hennes eget mönster styra.
        """
        weighted = self._band_weighted(claim, player)
        base = self.band_bluff_rate(claim)
        return (weighted.bluffs + POOL_STRENGTH * base) / (
            weighted.count + POOL_STRENGTH
        )

    def bluff_ratio_at(self, claim: int, player: str) -> float:
        """Spelarens benägenhet i bandet, relativt bordet i samma band.

        Samma relativitet som :meth:`bluff_ratio`, men räknad där påståendet
        ligger. Det är skillnaden mellan "hon bluffar ofta" och "hon bluffar ofta
        **högt**": en spelare som är ärlig på låga påståenden och vild på höga
        får rätt faktor på varje nivå i stället för en som ligger mittemellan.
        """
        base = self.band_bluff_rate(claim)
        if base <= 0.0:
            return 1.0
        return self.player_bluff_rate(player, claim) / base

    def bluff_ratio(self, player: str) -> float:
        """Spelarens bluffbenägenhet **relativt** bordet, kring 1,0.

        Detta är nyckeln till bedömningen. Att byta ut den påståendespecifika tron mot
        spelarens *absoluta* bluff-frekvens vore ett fel: ett lågt påstående (där
        nästan ingen bluffar, nivåns bluff-frekvens är nära noll) skulle då plötsligt
        bedömas med t.ex. 0,4 och agenten skulle syna påståenden som nästan alltid är
        sanna. I stället skalas tron **relativt** bordets nivå: en spelare
        som bluffar dubbelt så ofta som normalt får ratio 2,0, och då dubblas
        synsannolikheten för varje påståendenivå.
        """
        base = self.table_bluff_rate()
        if base <= 0.0:
            return 1.0
        return self.bluff_estimate(player) / base

    def effective_prior(
        self, claim: int, player: str, *, opponent_profiling: float
    ) -> float:
        """Påståendespecifik tro på att en syn vinner, justerad för spelaren.

        ``opponent_profiling = 0`` ger bordets inlärda nivå (ingen bild av
        spelaren). ``opponent_profiling = 1`` ger spelarens relativa benägenhet
        fullt ut. Resultatet hålls inom rimliga gränser så en liten
        urvalsstorlek inte kan slå över.

        Kvoten räknas i påståendets **band** och är poolad mot bordet, så en
        spelare med få facit drar knappt iväg tron alls. Har hon inga facit alls i
        bandet gäller hennes benägenhet över alla nivåer, samma övergång som
        :meth:`bluff_factor` gör när profilen saknar bandtal.
        """
        base = self.level_bluff_rate(claim)
        if self._band_weighted(claim, player).count > 0.0:
            ratio = self.bluff_ratio_at(claim, player)
        else:
            ratio = self.bluff_ratio(player)
        return min(0.95, base * ratio ** opponent_profiling)

    def give_up_rate(self, player: str) -> float | None:
        """Hur ofta spelaren ger upp (skickar) i stället för att slå eller syna."""
        bucket = self.stats.get(player)
        if bucket is None or bucket.decisions == 0:
            return None
        return bucket.passes / bucket.decisions

    def call_rate(self, player: str) -> float | None:
        """Hur ofta spelaren synar i stället för att skicka/slå. Riskbenägenhet."""
        bucket = self.stats.get(player)
        if bucket is None or bucket.decisions == 0:
            return None
        return bucket.calls / bucket.decisions

    def call_ratio(self, player: str) -> float:
        """Spelarens synbenägenhet **relativt** bordet, kring 1,0.

        Samma konstruktion som :meth:`bluff_ratio`, och av samma skäl: den råa
        synfrekvensen ligger kring ``START_CALL_RATE`` för alla, så att sätta
        in den rakt på den 0–1-skala där 0,5 är neutral skulle få **varje**
        motståndare att se extremt försiktig ut. En spelare som synar dubbelt så
        ofta som normalt får i stället ratio 2,0.
        """
        rate = self.call_rate(player)
        base = self.table_call_rate()
        if rate is None or base <= 0.0:
            return 1.0
        return rate / base

    # -- Sekreterarens sammanställning ----------------------------------
    def evidence(self, player: str) -> dict:
        """Rå, **offentlig** sammanställning om ``player``. Ingen tolkning.

        Detta är vad sekreteraren har skrivit i protokollet: antal påståenden av
        varje sort, hur många som avslöjats, hur många av dem som var bluffar, hur
        spelaren svarat på påståenden. Motståndarprofilen byggs ur detta — men tolkningen görs
        av LLM:en, inte här. Alla tal är sådana en åskådare vid bordet hade
        kunnat räkna upp; inga dolda tärningar ingår.

        ``bluff_rate`` är rå: alla avslöjade påståenden väger lika. Den viktade
        frekvensen räknas av bedömaren ur samma räkning
        (:func:`meier.reading.bluff_rate`), så att LLM-spåret och aritmetiken
        dömer samma historik lika.
        """
        bucket = self.stats.get(player)
        if bucket is None:
            return {
                "claims_looked": 0,
                "claims_unlooked": 0,
                "claims_sent_on": 0,
                "claims_full_lap": 0,
                "revealed_looked": 0,
                "revealed_unlooked": 0,
                "revealed_sent_on": 0,
                "revealed_full_lap": 0,
                "bluffs_looked": 0,
                "bluffs_unlooked": 0,
                "bluffs_sent_on": 0,
                "bluffs_full_lap": 0,
                "revealed": 0,
                "revealed_bluffs": 0,
                "revealed_by_level": {},
                "bluffs_by_level": {},
                "decisions": 0,
                "passes": 0,
                "raises": 0,
                "calls": 0,
                "calls_won": 0,
                "decisions_by_band": {},
                "calls_by_band": {},
                "decisions_by_holder": {},
                "calls_by_holder": {},
                "bluff_rate": None,
                "pass_rate": None,
                "call_rate": None,
                "decision_variety": None,
            }
        revealed = bucket.revealed_total
        bluffs = bucket.bluffs_total
        return {
            "claims_looked": bucket.claims_looked,
            "claims_unlooked": bucket.claims_unlooked,
            "claims_sent_on": bucket.claims_sent_on,
            "claims_full_lap": bucket.claims_full_lap,
            "revealed_looked": bucket.revealed_looked,
            "revealed_unlooked": bucket.revealed_unlooked,
            "revealed_sent_on": bucket.revealed_sent_on,
            "revealed_full_lap": bucket.revealed_full_lap,
            "bluffs_looked": bucket.bluffs_looked,
            "bluffs_unlooked": bucket.bluffs_unlooked,
            "bluffs_sent_on": bucket.bluffs_sent_on,
            "bluffs_full_lap": bucket.bluffs_full_lap,
            "revealed": revealed,
            "revealed_bluffs": bluffs,
            "revealed_by_level": dict(bucket.revealed_by_level),
            "bluffs_by_level": dict(bucket.bluffs_by_level),
            "decisions": bucket.decisions,
            "passes": bucket.passes,
            "raises": bucket.raises,
            "calls": bucket.calls,
            "calls_won": bucket.calls_won,
            "decisions_by_band": dict(bucket.decisions_by_band),
            "calls_by_band": dict(bucket.calls_by_band),
            "decisions_by_holder": dict(bucket.decisions_by_holder),
            "calls_by_holder": dict(bucket.calls_by_holder),
            "bluff_rate": (bluffs / revealed) if revealed else None,
            "pass_rate": (bucket.passes / bucket.decisions) if bucket.decisions else None,
            "call_rate": (bucket.calls / bucket.decisions) if bucket.decisions else None,
            "decision_variety": self.decision_variety(player),
        }

    def has_evidence(self, player: str) -> bool:
        """Finns något alls att tolka? Annars är profilen bara bordet."""
        bucket = self.stats.get(player)
        if bucket is None:
            return False
        return bucket.revealed_total > 0 or bucket.decisions > 0

    def statistical_profile(self, player: str) -> OpponentProfile:
        """Deterministisk fallback-profil ur sekreterarens siffror.

        Används när ingen LLM finns, eller när LLM:en inte
        svarar. Den läser samma offentliga historik som LLM:en får se, men med
        enkel aritmetik i stället för tolkning. Utan data: bordet.
        """
        ev = self.evidence(player)
        if not self.has_evidence(player):
            return OpponentProfile()
        # Konfidensen räknas per fält och ur **spelarens** egna iakttagelser:
        # synbilden vilar på hennes svar, bluffbilden på hennes facit. Bordets
        # total säger hur mycket bordet vet, inte hur mycket vi vet om henne.
        # Talen är absoluta: spelarens egen frekvens, inte en benägenhet på en
        # skala kring 0,5. Saknas underlag är värdet ``None``, inte ett neutralt
        # tal som ser ut som en iakttagelse.
        bluff_rate = ev["bluff_rate"]
        call_rate = ev["call_rate"]
        if bluff_rate is None and call_rate is None:
            return OpponentProfile()
        return OpponentProfile(
            call_rate=call_rate,
            bluff_rate=bluff_rate,
            bluff_by_band=self._profile_bands(player),
            # Sekreteraren har inget direkt mått på förutsägbarhet, men den kan
            # se hur jämnt spelaren fördelar sina svar. Det är en grov men ärlig
            # proxy: en som alltid synar går att läsa, en som varierar gör det inte.
            # Är underlaget för tunt blir värdet None — inte en gissning.
            predictability=self.predictability_from_variety(player),
            guessed=self.guess_all(player),
            kind="okänd",
            call_confidence=self.call_confidence(player),
            bluff_confidence=self.bluff_confidence(player),
            source="statistik",
        )

    def guess_all(self, player: str) -> dict[str, float]:
        """Alla fyra gissningarna som går att göra, en i taget.

        Egenskapsvis, precis som en människa: varje gissning bygger bara på det
        som hör till den egenskapen. Den som inte går att gissa utelämnas i
        stället för att fyllas med ett mittental.
        """
        gissat: dict[str, float] = {}
        for trait in TRAITS:
            varde = self.guess(trait, player)
            if varde is not None:
                gissat[trait] = round(varde, 3)
        return gissat

    def _profile_bands(self, player: str) -> dict[int, float]:
        """Spelarens bluff-frekvens per band, för de band hon har facit i.

        Ett band utan egna facit tas inte med: där upprepar det poolade talet
        bara bordets egen frekvens, och att skriva ut den som en iakttagelse om
        spelaren vore att hitta på. Bilden faller då tillbaka på ``bluff_rate``.
        """
        band: dict[int, float] = {}
        for i in range(len(LEVEL_BANDS)):
            claim = next(c for c in CALL_ODDS if level_band(c) == i)
            if self._band_weighted(claim, player).count <= 0.0:
                continue
            band[i] = round(self.player_bluff_rate(player, claim), 3)
        return band

    def bluff_confidence(self, player: str) -> float:
        """Hur mycket av bluffbilden som är spelarens egna facit, 0–1.

        Vikten är ``n / (n + POOL_STRENGTH)``, alltså samma vikt som poolingen
        ger hennes tal. Ett fullt varv väger noll även här: den som måste höja
        säger inget om sig själv.
        """
        bucket = self.stats.get(player)
        if bucket is None:
            return 0.0
        weighted = reading.weighted_totals(
            bucket.revealed_by_kind(), bucket.bluffs_by_kind()
        )
        return _pooled_weight(weighted.count)

    def call_confidence(self, player: str) -> float:
        """Hur mycket av synbilden som är spelarens egna svar, 0–1.

        Samma kurva som :meth:`bluff_confidence`, men räknad på svar i stället
        för facit. Den gäller också förutsägbarheten, som läses ur samma svar.
        """
        bucket = self.stats.get(player)
        if bucket is None:
            return 0.0
        return _pooled_weight(float(bucket.decisions))

    def read_trust(self, profile: OpponentProfile, opponent_profiling: float) -> float:
        """Hur mycket en bedömning får styra, 0–1.

        ``opponent_profiling`` säger hur mycket bilden av motståndaren får väga.
        ``predictability`` säger hur läsbar **den här** motståndaren är. De två
        verkar tillsammans: en skicklig bedömare har ingen nytta av sin skicklighet
        mot en motståndare som byter spel hela tiden, och en oläsbar motståndare
        ger en svag bedömare nästan ingenting.

        Skalan är centrerad så att ``predictability = 0,5`` ger exakt samma
        vikt som ``opponent_profiling`` ensamt. Det gör att en **omätt** förutsägbarhet
        (``None``) inte ändrar något: då är ``scale`` 1,0 och beteendet är det
        gamla. Ett uppmätt värde drar däremot bedömningen uppåt eller nedåt.
        """
        if profile.predictability is None:
            scale = 1.0
        else:
            scale = 0.5 + profile.predictability
        return min(1.0, max(0.0, opponent_profiling * scale))

    def decision_variety(self, player: str) -> float | None:
        """Hur jämnt en spelares svar fördelar sig över de tre valen, 0–1.

        Det är ett **observerbart mått på förutsägbarhet**: en spelare som nästan
        alltid gör samma sak (alltid synar, alltid skickar) går att förutsäga, en
        som väljer jämnt mellan alla tre gör det inte.

        Värdet är den normerade entropin över ``slå``, ``skicka`` och ``syna``.
        0 betyder att spelaren alltid gjort samma val, 1 att valen är helt jämnt
        fördelade. ``None`` när underlaget är för tunt (färre än
        ``VARIETY_MIN_DECISIONS`` svar), för då säger måttet ingenting.

        Detta är en grov proxy, inte en egentlig mätning av spelarens slump: den
        fångar *variationen i val*, inte om variationen är klok. Den räcker för
        att skilja en maskin från en motståndare som är svår att genomskåda.
        """
        bucket = self.stats.get(player)
        if bucket is None or bucket.decisions < VARIETY_MIN_DECISIONS:
            return None
        counts = [bucket.raises, bucket.passes, bucket.calls]
        total = sum(counts)
        if total <= 0:
            return None
        entropy = 0.0
        for c in counts:
            if c:
                p = c / total
                entropy -= p * math.log(p)
        return min(1.0, entropy / math.log(len(counts)))

    def predictability_from_variety(self, player: str) -> float | None:
        """Förutsägbarhet ur :meth:`decision_variety`, centrerad mot bordets normal.

        ``variety`` mäts mot ``START_VARIETY``: en spelare som varierar som
        folk mest får **0,5**, en som alltid gör samma sak får **1,0** och en som
        varierar mer än normalt får ned mot **0,0**. Skalan är den samma som
        LLM:ens ``estimated_predictability``, så de två kan jämföras.

        ``None`` när underlaget är för tunt.
        """
        variety = self.decision_variety(player)
        if variety is None:
            return None
        # Tvåsidig skala kring bordets normal: den som varierar som folk mest får
        # 0,5, den som alltid gör samma sak 1,0 och den som varierar mer än
        # normalt går mot 0,0. Normalvariationen ligger nära taket, så de två
        # sidorna har olika långt att gå och delas var för sig.
        if variety <= START_VARIETY:
            span = max(1e-9, START_VARIETY)
            return _clamp01(0.5 + 0.5 * (START_VARIETY - variety) / span)
        span = max(1e-9, 1.0 - START_VARIETY)
        return _clamp01(0.5 - 0.5 * (variety - START_VARIETY) / span)

    # -- Gissningar om motståndarens egenskaper --------------------------
    def guess(self, trait: str, player: str) -> float | None:
        """En gissning om **en** av motståndarens fyra egenskaper, 0–1.

        Egenskaperna tas en i taget, för det är så en människa läser av en
        motståndare: först "är hon rädd om livet?", sedan "räknar hon eller
        chansar hon?", och så vidare. ``None`` betyder att det spelaren sett
        inte pekar åt något håll — inte att egenskapen är medelmåttig.
        """
        if trait not in TRAITS:
            raise ValueError(f"okänd egenskap: {trait}")
        return getattr(self, f"{trait}_guess")(player)

    def caution_guess(self, player: str) -> float | None:
        """Hur rädd hon verkar vara om sina liv.

        Det spelaren ser är hur ofta hon synar jämfört med bordet. Gissningen är
        ``1 / (1 + kvoten)``: synar hon som bordet hamnar hon på 0,5, synar hon
        dubbelt så ofta blir hon en våghals (0,33) och hälften så ofta en fegis
        (0,67). Ett enkelt mått, för en människa räknar inte odds vid bordet.
        """
        rate = self.call_rate(player)
        base = self.table_call_rate()
        if rate is None or base <= 0.0:
            return None
        return 1.0 / (1.0 + rate / base)

    def statistics_trust_guess(self, player: str) -> float | None:
        """Hur mycket hon verkar lita på tärningarna i stället för på bordet.

        Det spelaren ser är vad hon gör med de **starka** påståendena.
        Tärningarna säger att ett sådant nästan alltid är falskt, så en som
        följer tärningarna synar dem. En som i stället går på bordet har sett
        att den som höjer oftast har täckning, och lägger sig. Gissningen är hur
        nära tärningarnas egen synfrekvens hon ligger: synar hon dem som
        tärningarna säger blir det 1, synar hon dem aldrig blir det 0.

        Försiktighet drar gissningen nedåt, eftersom en försiktig spelare synar
        mindre överallt. Det är priset för att regeln ska gå att säga i en
        mening; de svaga påståendena synar nästan ingen, så de bär ingen
        upplysning om tilltron.
        """
        bucket = self.stats.get(player)
        if bucket is None:
            return None
        stark = sum(bucket.decisions_by_band.get(b, 0) for b in STRONG_BANDS)
        stark_syn = sum(bucket.calls_by_band.get(b, 0) for b in STRONG_BANDS)
        if stark < GUESS_MIN_DECISIONS:
            return None
        return _clamp01((stark_syn / stark) / dice_call_rate(STRONG_BANDS))

    def unpredictability_guess(self, player: str) -> float | None:
        """Hur svår hon verkar vara att förutse.

        Det spelaren ser är om hon gör samma sak i samma läge eller överraskar.
        Måttet är variationen i hennes svar: alltid samma val betyder lätt att läsa,
        jämn fördelning över alla tre betyder svår.
        """
        return self.decision_variety(player)

    def opponent_profiling_guess(self, player: str) -> float | None:
        """Hur mycket hon verkar spela motståndaren i stället för korten.

        Det spelaren ser är om hon behandlar olika spelare olika: synar den
        kände bluffaren och lägger sig för den försiktige. Gissningen är
        spridningen i hennes synfrekvens mellan de motståndare hon mött
        tillräckligt ofta. Behandlar hon alla lika blir spridningen noll, och då
        syns ingen profilering alls.
        """
        bucket = self.stats.get(player)
        if bucket is None:
            return None
        frekvenser = [
            bucket.calls_by_holder.get(namn, 0) / antal
            for namn, antal in bucket.decisions_by_holder.items()
            if antal >= GUESS_MIN_MEETINGS
        ]
        if len(frekvenser) < 2:
            return None
        return _clamp01((max(frekvenser) - min(frekvenser)) / 0.5)

    def bluff_factor(self, profile: OpponentProfile, claim: int | None = None) -> float:
        """Översätt en motståndarprofils ``bluff_rate`` till en **relativ** faktor.

        Faktorn är kring 1,0 och multipliceras på den påståendespecifika tron, precis
        som :meth:`bluff_ratio`. Profilen bär en **absolut** frekvens; faktorn blir
        kvoten mot bordets nivå, så en spelare som bluffar dubbelt så ofta som
        bordet får 2,0. Saknas underlag blir faktorn 1,0.

        Bär profilen tal för **påståendets band** används det, och jämförelsen
        görs mot bordets tal i samma band. Bandtalet är redan poolat mot bordet,
        så det dämpas inte en gång till — då skulle urvalet räknas två gånger.

        Saknar hon facit i bandet gäller i stället hennes tal över alla nivåer,
        dämpat av profilens konfidens. En benägenhet flyttar med mellan nivåer —
        den som bluffar högt bluffar oftast lågt också — men ett tal som vilar på
        andra nivåer väger lättare än ett som vilar på hennes egna facit här.
        """
        if claim is not None and level_band(claim) in profile.bluff_by_band:
            base = self.band_bluff_rate(claim)
            if base <= 0.0:
                return 1.0
            rate = profile.bluff_by_band[level_band(claim)]
            return max(0.25, min(4.0, rate / base))
        if profile.bluff_rate is None:
            return 1.0
        base = self.table_bluff_rate()
        if base <= 0.0:
            return 1.0
        raw = max(0.25, min(4.0, profile.bluff_rate / base))
        return 1.0 + profile.bluff_confidence * (raw - 1.0)

    def call_factor(self, profile: OpponentProfile) -> float:
        """Översätt motståndarens ``call_rate`` till en faktor på **synbenägenheten**.

        Skild från :meth:`bluff_factor`, som handlar om hur ofta motståndaren
        *bluffar*. Den här handlar om hur ofta den *synar*. Skillnaden spelar
        roll: en ärlig spelare kan vara synbenägen, och en bluffare kan vara
        feg. Faktorn är kring 1,0 och multipliceras på ``p_called`` i påståendebeslutet.

        Profilen bär en **absolut** synfrekvens; faktorn blir kvoten mot bordets
        nivå, så en motståndare som synar dubbelt så ofta som bordet får 2,0.
        Faktorn dämpas av konfidensen, precis som :meth:`bluff_factor`, så en tunn
        gissning knappt märks. Saknas underlag blir faktorn 1,0.
        """
        if profile.call_rate is None:
            return 1.0
        base = self.table_call_rate()
        if base <= 0.0:
            return 1.0
        raw = max(0.25, min(4.0, profile.call_rate / base))
        return 1.0 + profile.call_confidence * (raw - 1.0)

    def reveal_count(self) -> int:
        """Antal synar som avgjorts vid bordet hittills, alla spelare räknade."""
        return sum(s.revealed_total for s in self.stats.values())

    def evidence_strength(self) -> float:
        """Hur starkt underlaget är **över hela bordet**, 0–1.

        Räknar alla synar som avgjorts hittills — oavsett vem de gällde. Det är
        den enklaste ärliga måttstocken på hur mycket bordet faktiskt vet: varje
        syn är ett facit som avslöjat en dold tärning för alla.

        Kurvan är mättad: de första synarna ger mycket, de senare allt mindre.
        ``strength = n / (n + REVEAL_HALF_LIFE)``. Med halvlivet 3 ger 1 syn
        0,25, 3 synar 0,50 och 9 synar 0,75 — en bild byggd på en enda syn
        väger alltså en fjärdedel av en mogen bild.
        """
        n = self.reveal_count()
        return n / (n + REVEAL_HALF_LIFE) if n > 0 else 0.0

    def to_dict(self) -> dict:
        return {
            "prior_q": self.prior_q,
            "players": {name: s.to_dict() for name, s in self.stats.items()},
        }
