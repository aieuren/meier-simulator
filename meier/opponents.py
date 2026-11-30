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

En bluff kan alltså bara räknas **efter** att rundan avslöjats genom en syn.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import reading
from .policy import DEFAULT_Q

#: Styrka på förhandstron. Med ``alpha`` "låtsas" vi ha sett ``alpha`` påstående som
#: betett sig som den globala tron. Högre värde = trögare inlärning.
PRIOR_STRENGTH = 4.0

#: Hur mycket ett avslöjat påstående **utan att titta** väger mot ett avslöjat frivilligt påstående.
#: Ett slag är ett svagare löfte (spelaren såg inte tärningarna), men det är
#: fortfarande en bluff motståndarna ser, så det väger mer än noll.
#: Sätten ett påstående kan komma till. Sekreteraren räknar dem var för sig och
#: lägger ingen vikt vid dem; hur tungt ett slag väger är läsarens sak.
CLAIM_KINDS = ("looked", "unlooked", "sent_on", "full_lap")

#: Neutral bluffbenägenhet i motståndarprofilen. Profilens tal är **relativa**
#: mot detta: ``bluff_tendency = 0,5`` betyder "bluffar som folk gör mest".
#: Talet är medvetet inte samma som ``DEFAULT_Q`` — ``DEFAULT_Q`` är en uppmätt
#: *bluff-frekvens*, medan profilens tal är en *benägenhet* på en neutral skala
#: där 0,5 är mitten. Översättningen sker i
#: :meth:`OpponentTracker.bluff_factor`.
NEUTRAL_BLUFF = 0.5

#: Neutral synbenägenhet i :meth:`OpponentTracker.call_factor`.
NEUTRAL_CALL = 0.5

#: Minsta antal svar innan :meth:`OpponentTracker.decision_variety` säger något.
#: Med färre blir entropin ren slump och skulle se ut som en bedömning.
VARIETY_MIN_DECISIONS = 4

#: Typisk synfrekvens vid bordet, uppmätt över 500 matcher utan LLM (alla fyra
#: rollerna låg på 26–27 %). Används av :meth:`OpponentTracker.call_ratio` för att
#: skala en spelares synfrekvens **relativt** populationen — inte som ett absolut
#: mått på den 0–1-skala där 0,5 är neutral.
#:
#: Talet drevs av regelbytet i 9057290, då spelaren fick svara "slå" i stället
#: för att tvingas syna: andelen synar gick från 17,9 % till 25,6 %. Tärningarnas
#: form spelar liten roll (25,6 % med areamodellen mot 26,3 % med rymdvinkeln),
#: men mät om talet när spelets svar ändras, inte när ``FACE_WEIGHTS`` gör det.
POPULATION_CALL_RATE = 0.265

#: Typisk variation i svaren vid bordet, uppmätt över 60 matcher utan LLM
#: (median 0,82, medel 0,76 på den normerade entropin). Används av
#: :meth:`OpponentTracker.predictability_from_variety` som **mittpunkt**:
#: en spelare på den här nivån ska bedömas som varken lätt eller svår att läsa.
#: Utan mittpunkten hamnade varje normal spelare på "svår att läsa", eftersom
#: entropin nästan alltid ligger högt — då vore måttet en konstant, inte en
#: iakttagelse. Mät om talet när spelets svarsval ändras.
POPULATION_VARIETY = 0.82

#: Hur många synar (facit) bordet behöver innan underlaget räknas som starkt.
#: Används av :meth:`OpponentTracker.evidence_strength`, som dämpar LLM:ens
#: konfidens: en bild byggd på en enda syn ska inte väga som en på tjugo.
REVEAL_HALF_LIFE = 3.0


@dataclass(frozen=True)
class OpponentProfile:
    """En agents **uppskattning** av en annan spelare.

    Detta är en gissning byggd ur offentligt observerbart beteende — aldrig ur
    motståndarens verkliga parametrar. Varje tal ligger mellan 0 och 1.

    ``call_tendency``  – hur ofta motståndaren synar, relativt bordet.
    ``bluff_tendency`` – hur ofta motståndaren bluffar, relativt bordet.
    ``predictability`` – hur förutsägbar motståndaren är, eller ``None`` när
                         ingen har bedömt det. ``None`` betyder **inte** "medel":
                         det betyder att värdet saknas, och då ska beskrivningen
                         säga det i stället för att hitta på en egenskap.
    ``kind``           – kort etikett, t.ex. "bluffbenägen" eller "försiktig".
    ``confidence``     – hur säker uppskattningen är.
    ``source``         – varifrån profilen kommer: ``"llm"``, ``"statistik"``
                         (sekreterarens sammanställning utan LLM) eller
                         ``"population"`` (ingen data alls).
    """

    call_tendency: float = NEUTRAL_CALL
    bluff_tendency: float = NEUTRAL_BLUFF
    predictability: float | None = None
    kind: str = "okänd"
    confidence: float = 0.0
    source: str = "population"

    def __post_init__(self) -> None:
        for name in ("call_tendency", "bluff_tendency", "confidence"):
            object.__setattr__(self, name, _clamp01(getattr(self, name)))
        if self.predictability is not None:
            object.__setattr__(
                self, "predictability", _clamp01(self.predictability)
            )

    def to_dict(self) -> dict:
        return {
            "call_tendency": round(self.call_tendency, 3),
            "bluff_tendency": round(self.bluff_tendency, 3),
            "predictability": (
                None
                if self.predictability is None
                else round(self.predictability, 3)
            ),
            "kind": self.kind,
            "confidence": round(self.confidence, 3),
            "source": self.source,
        }

    def describe(self) -> str:
        """Motståndarbilden i klartext, med siffrorna i parentes.

        Tanken är att en människa ska kunna läsa vad agenten *tror* om en
        motståndare utan att tolka råa tal. Siffrorna står kvar i parentesen så
        att beskrivningen går att kontrollera.

        Ett värde som inte är satt skrivs som **inte bedömd** i stället för som
        ett neutralt tal. Annars ser en gissning på 0,5 ut som en iakttagelse.
        """
        if self.source == "population":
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
        return (
            f"{self.kind.capitalize()}: {_bluff_words(self.bluff_tendency)}, "
            f"{_call_words(self.call_tendency)} och {predict_words} "
            f"(bluff {pct(self.bluff_tendency)}, syn {pct(self.call_tendency)}, "
            f"{predict_numbers}; "
            f"{_confidence_words(self.confidence)})."
        )


def pct(value: float) -> str:
    """Ett tal 0–1 som procenttext, för läsbara beskrivningar."""
    return f"{round(value * 100)} %"


def describe_params(
    caution: float,
    statistics: float,
    unpredictability: float,
    reading: float,
) -> str:
    """En spelares **egna profil** i klartext, med siffrorna i parentes.

    Används i spelarlistan. Detta är spelarens kända inställning, till skillnad
    från :meth:`OpponentProfile.describe`, som är en *gissning* om någon annan.
    """
    if reading <= 0.0:
        reading_words = "läser ingen motståndare"
    elif reading < 0.35:
        reading_words = "läser motståndarna lite"
    elif reading < 0.6:
        reading_words = "läser motståndarna"
    else:
        reading_words = "läser motståndarna noga"
    return (
        f"{_caution_words(caution).capitalize()}, "
        f"{_statistics_words(statistics)} och "
        f"{_unpredictability_words(unpredictability)}; {reading_words} "
        f"(försiktighet {pct(caution)}, statistik {pct(statistics)}, "
        f"oförutsägbarhet {pct(unpredictability)}, läsning {pct(reading)})."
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


def _statistics_words(statistics: float) -> str:
    if statistics < 0.25:
        return "spelar på känsla"
    if statistics < 0.45:
        return "lutar åt känslan"
    if statistics < 0.6:
        return "väger in sannolikheter"
    if statistics < 0.75:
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


def _call_words(call_tendency: float) -> str:
    if call_tendency < 0.25:
        return "synar nästan aldrig"
    if call_tendency < 0.45:
        return "synar sällan"
    if call_tendency < 0.6:
        return "synar ibland"
    if call_tendency < 0.75:
        return "synar ofta"
    return "synar nästan alltid"


def _bluff_words(bluff_tendency: float) -> str:
    if bluff_tendency < 0.25:
        return "bluffar nästan aldrig"
    if bluff_tendency < 0.45:
        return "bluffar sällan"
    if bluff_tendency < 0.6:
        return "bluffar lagom mycket"
    if bluff_tendency < 0.75:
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

    def revealed_by_kind(self) -> dict[str, int]:
        return {kind: getattr(self, f"revealed_{kind}") for kind in CLAIM_KINDS}

    def bluffs_by_kind(self) -> dict[str, int]:
        return {kind: getattr(self, f"bluffs_{kind}") for kind in CLAIM_KINDS}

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

    global_q: float = DEFAULT_Q
    prior_strength: float = PRIOR_STRENGTH
    stats: dict[str, OpponentStats] = field(default_factory=dict)

    def _bucket(self, player: str) -> OpponentStats:
        return self.stats.setdefault(player, OpponentStats())

    # -- Offentliga observationer ---------------------------------------
    def observe_claim(self, player: str, *, kind: str) -> None:
        """En spelare säger ett påstående. Alla räknas, var för sig.

        ``kind`` är ett av :data:`CLAIM_KINDS`. Sekreteraren räknar sorterna och
        lägger ingen vikt vid dem; vad ett slag väger är läsarens tolkning.
        """
        if kind not in CLAIM_KINDS:
            raise ValueError(f"okänd påståendetyp: {kind}")
        bucket = self._bucket(player)
        field = f"claims_{kind}"
        setattr(bucket, field, getattr(bucket, field) + 1)

    def observe_decision(self, player: str, action: str) -> None:
        """En spelare svarar på ett påstående: ``slå``, ``skicka`` eller ``syna``."""
        bucket = self._bucket(player)
        bucket.decisions += 1
        if action == "skicka":
            bucket.passes += 1
        elif action == "slå":
            bucket.raises += 1
        elif action == "syna":
            bucket.calls += 1

    @staticmethod
    def _bump_level(table: dict[int, dict[str, int]], level: int, kind: str) -> None:
        row = table.setdefault(level, {})
        row[kind] = row.get(kind, 0) + 1

    def reveal(self, player: str, *, was_bluff: bool, kind: str, claim: int) -> None:
        """Facit efter en syn: var spelarens påstående en bluff?

        Anropas **bara** när tärningarna redan är avslöjade och rundan är avgjord.
        Attribueras till den som *bar* påståendet, alltså den som förlorar livet om
        det fälls — även när påståendet skickats vidare.

        Alla sorter räknas, och samma facit bokförs per påståendenivå. Det är ur
        den räkningen formen över nivåerna kan läras, i stället för att mätas i
        förväg. Hur tungt varje sort väger är läsarens sak, se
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
        n = weighted.count + self.prior_strength
        hits = weighted.bluffs + self.prior_strength * self.global_q
        return hits / n

    def bluff_ratio(self, player: str) -> float:
        """Spelarens bluffbenägenhet **relativt** populationen, kring 1,0.

        Detta är nyckeln till läsningen. Att byta ut den påståendespecifika tron mot
        spelarens *absoluta* bluff-frekvens vore ett fel: ett lågt påstående (där
        nästan ingen bluffar, ``CALL_PRIOR[claim] ≈ 0,05``) skulle då plötsligt
        bedömas med t.ex. 0,4 och agenten skulle syna påståenden som nästan alltid är
        sanna. I stället skalas tron **relativt** populationens nivå: en spelare
        som bluffar dubbelt så ofta som normalt får ratio 2,0, och då dubblas
        synsannolikheten för varje påståendenivå.
        """
        if self.global_q <= 0.0:
            return 1.0
        return self.bluff_estimate(player) / self.global_q

    def effective_prior(self, claim: int, player: str, *, reading: float) -> float:
        """Påståendespecifik tro på att en syn vinner, justerad för spelaren.

        ``reading = 0`` ger den frysta populationstabellen (ingen läsning).
        ``reading = 1`` ger spelarens relativa benägenhet fullt ut. Resultatet
        hålls inom rimliga gränser så en liten urvalsstorlek inte kan slå över.
        """
        from .policy import CALL_PRIOR

        base = CALL_PRIOR[claim]
        ratio = self.bluff_ratio(player) ** reading
        return min(0.95, base * ratio)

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
        """Spelarens synbenägenhet **relativt** populationen, kring 1,0.

        Samma konstruktion som :meth:`bluff_ratio`, och av samma skäl: den råa
        synfrekvensen ligger kring ``POPULATION_CALL_RATE`` för alla, så att sätta
        in den rakt på den 0–1-skala där 0,5 är neutral skulle få **varje**
        motståndare att se extremt försiktig ut. En spelare som synar dubbelt så
        ofta som normalt får i stället ratio 2,0.
        """
        rate = self.call_rate(player)
        if rate is None or POPULATION_CALL_RATE <= 0.0:
            return 1.0
        return rate / POPULATION_CALL_RATE

    # -- Sekreterarens sammanställning ----------------------------------
    def evidence(self, player: str) -> dict:
        """Rå, **offentlig** sammanställning om ``player``. Ingen tolkning.

        Detta är vad sekreteraren har skrivit i protokollet: antal påståenden av
        varje sort, hur många som avslöjats, hur många av dem som var bluffar, hur
        spelaren svarat på påståenden. Motståndarprofilen byggs ur detta — men tolkningen görs
        av LLM:en, inte här. Alla tal är sådana en åskådare vid bordet hade
        kunnat räkna upp; inga dolda tärningar ingår.

        ``bluff_rate`` är rå: alla avslöjade påståenden väger lika. Den viktade
        frekvensen räknas av läsaren ur samma räkning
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
            "bluff_rate": (bluffs / revealed) if revealed else None,
            "pass_rate": (bucket.passes / bucket.decisions) if bucket.decisions else None,
            "call_rate": (bucket.calls / bucket.decisions) if bucket.decisions else None,
            "decision_variety": self.decision_variety(player),
        }

    def has_evidence(self, player: str) -> bool:
        """Finns något alls att tolka? Annars är profilen bara populationen."""
        bucket = self.stats.get(player)
        if bucket is None:
            return False
        return bucket.revealed_total > 0 or bucket.decisions > 0

    def statistical_profile(self, player: str) -> OpponentProfile:
        """Deterministisk fallback-profil ur sekreterarens siffror.

        Används när ingen LLM finns (utvärderingsläget) eller när LLM:en inte
        svarar. Den läser samma offentliga historik som LLM:en får se, men med
        enkel aritmetik i stället för tolkning. Utan data: populationen.
        """
        ev = self.evidence(player)
        if not self.has_evidence(player):
            return OpponentProfile()
        # Samma tak som LLM-läsningen: underlaget över hela bordet sätter
        # konfidensen, så en bild byggd på en enda syn inte räknas som säker.
        confidence = self.evidence_strength()
        # Skalan är centrerad kring NEUTRAL_BLUFF = "bluffar som folk gör mest".
        # En rå bluff-frekvens (~0,72 för en vanlig spelare) skulle annars lägga
        # varje spelare över mitten och skruva upp tron i onödan. Därför skalas
        # benägenheten **relativt** populationen, precis som ``bluff_ratio``.
        bluff_tendency = (
            NEUTRAL_BLUFF * self.bluff_ratio(player)
            if ev["bluff_rate"] is not None
            else NEUTRAL_BLUFF
        )
        # Synbenägenheten skalas **relativt** populationen, av samma skäl: den
        # råa synfrekvensen ligger kring ``POPULATION_CALL_RATE`` för alla, så att
        # sätta in den rakt på 0–1-skalan (där 0,5 är neutral) skulle få varje
        # motståndare att se extremt försiktig ut. Ratio 1,0 = synar som folk mest.
        call_tendency = (
            NEUTRAL_CALL * self.call_ratio(player)
            if ev["call_rate"] is not None
            else NEUTRAL_CALL
        )
        if ev["bluff_rate"] is None and ev["call_rate"] is None:
            return OpponentProfile()
        return OpponentProfile(
            call_tendency=call_tendency,
            bluff_tendency=bluff_tendency,
            # Sekreteraren har inget direkt mått på förutsägbarhet, men den kan
            # se hur jämnt spelaren fördelar sina svar. Det är en grov men ärlig
            # proxy: en som alltid synar går att läsa, en som varierar gör det inte.
            # Är underlaget för tunt blir värdet None — inte en gissning.
            predictability=self.predictability_from_variety(player),
            kind="okänd",
            confidence=confidence,
            source="statistik",
        )

    def read_trust(self, profile: OpponentProfile, reading: float) -> float:
        """Hur mycket en läsning får styra, 0–1.

        ``reading`` säger hur duktig spelaren är på att läsa motståndare.
        ``predictability`` säger hur läsbar **den här** motståndaren är. De två
        verkar tillsammans: en skicklig läsare har ingen nytta av sin skicklighet
        mot en motståndare som byter spel hela tiden, och en oläsbar motståndare
        ger en svag läsare nästan ingenting.

        Skalan är centrerad så att ``predictability = 0,5`` ger exakt samma
        vikt som ``reading`` ensamt. Det gör att en **omätt** förutsägbarhet
        (``None``) inte ändrar något: då är ``scale`` 1,0 och beteendet är det
        gamla. Ett uppmätt värde drar däremot läsningen uppåt eller nedåt.
        """
        if profile.predictability is None:
            scale = 1.0
        else:
            scale = 0.5 + profile.predictability
        return min(1.0, max(0.0, reading * scale))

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
        att skilja en maskin från en svårläst motståndare.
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

        ``variety`` mäts mot ``POPULATION_VARIETY``: en spelare som varierar som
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
        if variety <= POPULATION_VARIETY:
            span = max(1e-9, POPULATION_VARIETY)
            return _clamp01(0.5 + 0.5 * (POPULATION_VARIETY - variety) / span)
        span = max(1e-9, 1.0 - POPULATION_VARIETY)
        return _clamp01(0.5 - 0.5 * (variety - POPULATION_VARIETY) / span)

    def bluff_factor(self, profile: OpponentProfile) -> float:
        """Översätt en motståndarprofils ``bluff_tendency`` till en **relativ** faktor.

        Faktorn är kring 1,0 och multipliceras på den påståendespecifika tron, precis
        som :meth:`bluff_ratio`. ``bluff_tendency = 0,5`` (neutralt) ger 1,0; en
        spelare som bedöms bluffa dubbelt så ofta ger 2,0. Faktorn dämpas av
        profilens konfidens, så en osäker gissning inte får slå över populationstron.
        """
        span = max(1e-9, 1.0 - NEUTRAL_BLUFF)
        raw = 1.0 + (profile.bluff_tendency - NEUTRAL_BLUFF) / span
        raw = max(0.25, min(4.0, raw))
        c = profile.confidence
        return 1.0 + c * (raw - 1.0)

    def call_factor(self, profile: OpponentProfile) -> float:
        """Översätt motståndarens ``call_tendency`` till en faktor på **synbenägenheten**.

        Skild från :meth:`bluff_factor`, som handlar om hur ofta motståndaren
        *bluffar*. Den här handlar om hur ofta den *synar*. Skillnaden spelar
        roll: en ärlig spelare kan vara synbenägen, och en bluffare kan vara
        feg. Faktorn är kring 1,0 och multipliceras på ``p_called`` i påståendebeslutet.

        ``call_tendency = 0,5`` (neutralt) ger 1,0. En motståndare som bedöms syna
        dubbelt så ofta ger 2,0. Faktorn dämpas av konfidensen, precis som
        :meth:`bluff_factor`, så en tunn gissning knappt märks.
        """
        span = max(1e-9, 1.0 - NEUTRAL_CALL)
        raw = 1.0 + (profile.call_tendency - NEUTRAL_CALL) / span
        raw = max(0.25, min(4.0, raw))
        c = profile.confidence
        return 1.0 + c * (raw - 1.0)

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
            "global_q": self.global_q,
            "players": {name: s.to_dict() for name, s in self.stats.items()},
        }
