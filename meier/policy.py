"""Regelstyrd policy-kärna för Meier.

Den här modulen är ryggraden i regelspelaren (se ``docs/agent-model.md``).
Den räknar fram ett drag ur speltillståndet och agentens parametrar.

Policyn styr bara när ingen LLM finns: ``axel`` spelar alltid så, och
alla roller spelar så när en serie körs med ``with_llm=False``. Finns en
LLM-klient är det modellen som fattar besluten
(:class:`~meier.agents.strategic.StrategicAgent`), och då anropas policyn inte
alls. Profilens parametrar följer ändå med: de beskrivs som profil i
systemprompten, och ``motståndarkoll`` styr hur motståndarhistoriken vägs in.

Slumpen i spelarens egna val är liten och styrs av ``oförutsägbarhet``.

Tre delar:

- ``OUTCOME_P`` – exakt sannolikhet för vart och ett av de 21 utfallen, härledd
  ur ``rules.FACE_WEIGHTS`` (de avlånga tärningarna). Ingen skattning.
- ``CallOdds`` – förväntade liv vid en syn på ett givet påstående, plus tröskeln ``q*``
  där en syn går jämnt upp.
- ``BasePolicy`` – en stark, fryst referensagent som maximerar förväntad
  överlevnad. Den har en tro ``q`` per påståendenivå, lärd ur bordets facit, och
  bedömer aldrig enskilda motståndare.

Meier har inga poäng per steg — bara liv. Målet är därför förväntade kvarvarande
liv, inte "poäng nästa steg".
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from itertools import product

from . import legality, rules
from .taktik import Tal, Taktikregel

# -- Exakt sannolikhetsmodell ------------------------------------------------

def _outcome_probabilities() -> dict[int, float]:
    """Exakt P(utfall) för alla 21 utfall, ur tärningarnas vikter."""
    weights = rules.FACE_WEIGHTS
    total = sum(weights) ** 2
    probs = {value: 0.0 for value in rules.RANKING}
    for a, b in product(range(1, 7), repeat=2):
        probs[rules.read_dice(a, b)] += weights[a - 1] * weights[b - 1] / total
    return probs


#: P(utfall) för varje giltigt värde. Summan är 1,0.
OUTCOME_P: dict[int, float] = _outcome_probabilities()


def outcome_probability(value: int) -> float:
    """Sannolikheten att ett slag visar exakt ``value``."""
    return OUTCOME_P[value]


def at_least_probability(value: int) -> float:
    """P(tärningarna visar ``value`` eller högre)."""
    return sum(p for v, p in OUTCOME_P.items() if rules.compare(v, value) >= 0)


def lives_lost(claim: int, shown: int) -> int:
    """Antal liv som förloras vid en syn. Meier kostar dubbelt, på båda sidor."""
    return 2 if (rules.is_meier(claim) or rules.is_meier(shown)) else 1


def _strength(value: int) -> float:
    """Hur högt ett värde är i rangordningen, 0 (31) till 1 (Meier).

    Proxy för hur attraktivt ett påstående är att syna: ju högre påstående, desto
    billigare är synen, eftersom synaren vinner oftare och Meier kostar två liv. Det
    är spelets egen ordning, inte en mätning av tidigare matcher.
    """
    return 1.0 - rules.rank(value) / (len(rules.RANKING) - 1)


#: Hur ett påstående restes, så som bordet ser det. Bara öppningen ändrar
#: bilden i bastaktiken; de övriga väntar på bedömningen.
OPENING = "öppning"


@dataclass(frozen=True)
class CallOdds:
    """Vad en syn på påståendet ``claim`` är värd, och när den går jämnt upp.

    ``l_win``  – förväntade liv som *den som bär påståendet* förlorar, givet att synaren vinner
                 (tärningarna visar lägre än påståendet).
    ``l_lose`` – förväntade liv som *synaren* förlorar, givet att synaren förlorar
                 (tärningarna visar påståendet eller högre).
    ``q_star`` – minsta bluff-sannolikhet där synen ger positivt spelvärde.

    ``annans_liv`` är vad en motståndares liv väger mot ett eget. Bara spelarens
    egna liv kan slå ut spelaren, så vinstsidan räknas ned med vikten.
    ``eget_liv`` är det omvända: vad spelarens eget liv väger, alltså hur dyrt
    det känns att förlora det. Försiktigheten sätter det, så att samma kalkyl
    kan dömas av en orädd och en försiktig spelare.
    """

    claim: int
    p_win: float  # P(tärningarna visar lägre än påståendet) — synaren vinner
    l_win: float
    l_lose: float

    def q_star(self, annans_liv: float = 1.0, eget_liv: float = 1.0) -> float:
        """Minsta bluff-tro där synen ger positivt spelvärde."""
        förlust = eget_liv * self.l_lose
        denom = annans_liv * self.l_win + förlust
        return förlust / denom if denom else 1.0

    def ev_call(
        self, q: float, annans_liv: float = 1.0, eget_liv: float = 1.0
    ) -> float:
        """Spelvärdet för synaren, givet blufftron ``q``.

        Positivt värde betyder att synen är lönsam i spelvärde.
        """
        return q * annans_liv * self.l_win - (1.0 - q) * eget_liv * self.l_lose

    def call_is_profitable(
        self, q: float, annans_liv: float = 1.0, eget_liv: float = 1.0
    ) -> bool:
        return self.ev_call(q, annans_liv, eget_liv) > 0.0


def _call_odds(claim: int) -> CallOdds:
    lo = [v for v in rules.RANKING if rules.compare(v, claim) < 0]   # synaren vinner
    hi = [v for v in rules.RANKING if rules.compare(v, claim) >= 0]  # synaren förlorar
    p_lo = sum(OUTCOME_P[v] for v in lo)
    p_hi = sum(OUTCOME_P[v] for v in hi)
    l_win = sum(lives_lost(claim, v) * OUTCOME_P[v] for v in lo) / p_lo if p_lo else 0.0
    l_lose = sum(lives_lost(claim, v) * OUTCOME_P[v] for v in hi) / p_hi if p_hi else 0.0
    return CallOdds(claim=claim, p_win=p_lo, l_win=l_win, l_lose=l_lose)


#: Hur många liv slumpen som mest flyttar ett spelvärde, upp eller ner. Taket
#: gäller en helt oförutsägbar spelare; resten är ``oförutsägbarhet`` gånger så
#: mycket. Det står inte i någon fil, för det är samma för alla: det som skiljer
#: spelarna åt är hur mycket av taket de använder. Två tal som multipliceras hade
#: låtit taktiken släcka profilen, och en oförutsägbar spelare hade blivit mer
#: förutsägbar än en förutsägbar.
SLUMPMARGINAL = 0.3

#: CallOdds för varje giltigt påstående. Beräknas en gång.
CALL_ODDS: dict[int, CallOdds] = {value: _call_odds(value) for value in rules.RANKING}


# -- Agentens parametrar -----------------------------------------------------

@dataclass(frozen=True)
class AgentParams:
    """En agents profil: fyra värden, tre på skalan 0–1 och minnet som antal.

    ``försiktighet``     – hur gärna agenten undviker risk och låter andra ta
                            besluten. Den sätter hur tungt spelarens eget liv
                            väger, så hög försiktighet höjer tröskeln för att
                            syna, för att skicka vidare och för att slå.
    ``oförutsägbarhet``  – hur mycket agenten varierar sitt spel för att vara
                            svår att läsa.
    ``motståndarkoll``   – hur mycket agenten tänker på de andra. Talet väger
                            bilden av motståndaren mot tärningarna, och avgör
                            hur tungt platsen sist i varvet vägs in. Noll
                            betyder att bara tärningarna spelar.

    Förmågorna hör till personen, inte till sättet att spela: den som byter
    speltaktik tar dem med sig, och de går inte att lära ut till någon annan.

    ``minne``            – hur många avslöjade påståenden bakåt motståndarbilden
                            byggs på. ``None`` betyder hela serien.

    Bluffandet är **inte** en parameter. I Meier måste man höja över det som
    står, och då blir en del påståenden bluffar vad man än vill. Bluffen är ett
    nödvändigt ont i spelet, inte en egenskap hos profilen att skruva på.
    Storleken på höjningen är däremot ett val, men det valet ligger i taktiken
    (``sätt_att_bluffa``), inte i profilen: se :meth:`BasePolicy.decide_claim`.
    """

    försiktighet: float = 0.5
    oförutsägbarhet: float = 0.2
    motståndarkoll: float = 0.0
    minne: int | None = None

    def __post_init__(self) -> None:
        for name in (
            "försiktighet",
            "oförutsägbarhet",
            "motståndarkoll",
        ):
            v = getattr(self, name)
            if not 0.0 <= v <= 1.0:
                raise ValueError(f"{name} måste vara mellan 0 och 1, fick {v}")
        if self.minne is not None and (
            isinstance(self.minne, bool)
            or not isinstance(self.minne, int)
            or self.minne <= 0
        ):
            raise ValueError(
                f"minne måste vara ett heltal större än 0 eller None, fick {self.minne!r}"
            )


#: Spelarna och deras profiler bor i ``spelare/`` och ``profiler/``, och
#: ``meier/agents/roster.py`` läser dem. Parametrarna är den enda platsen
#: profilen får bo — inte i ett namn. Se registret för värdena och motiveringen.


# -- Beslut -----------------------------------------------------------------

@dataclass(frozen=True)
class Decision:
    """Ett färdigt beslut från policyn.

    ``action`` är en av ``"påstå"``, ``"slå"``, ``"syna"``, ``"skicka"`` eller
    ``"titta"``/``"unseen"`` (vid ett fullt varv). ``claim`` är satt för påstående och slå.
    ``reason`` är en kort maskinell motivering (LLM:en får formulera en rikare).
    """

    action: str
    claim: int | None = None
    reason: str = ""
    #: De alternativ policyn vägde, med sitt spelvärde. ``value``
    #: är det värdet efter slumpen som faktiskt avgjorde valet, ``base`` samma
    #: värde före. Skillnaden dem emellan är vad oförutsägbarheten kostade.
    options: list[dict] = field(default_factory=list)
    #: Värdet för det valda draget (efter slumpen), och tron ``q`` som låg bakom.
    value: float | None = None
    belief: float | None = None

    def to_dict(self) -> dict:
        return {
            "action": self.action,
            "claim": self.claim,
            "reason": self.reason,
            "options": self.options,
            "value": self.value,
            "belief": self.belief,
        }


#: Bordets samlade bluff-frekvens innan något avslöjats, som förhandstro för
#: sekreterarens räkning. Det är **inte** spelarens bild av ett påstående — den
#: bilden kommer ur tärningarna (se :meth:`BasePolicy.belief`). Talet används
#: bara där en frekvens över hela bordet ska mätas, och som nämnare när en
#: motståndares benägenhet mäts relativt bordet; i den kvoten tar den ut sig.
START_BLUFF_LEVEL = 0.4


@dataclass
class BasePolicy:
    """Stark referensagent som inte bedömer motståndarna.

    Den maximerar förväntad överlevnad och har en tro ``q`` per påståendenivå,
    lärd ur bordets facit. Den bedömer aldrig enskilda motståndare.

    ``rng`` styr hur mycket agenten varierar sitt spel (``oförutsägbarhet``)
    och var en tärningslik bluff landar. Varje policy får en egen slumptalare.
    """

    params: AgentParams = field(default_factory=AgentParams)
    q: float = START_BLUFF_LEVEL
    rng: random.Random = field(default_factory=random.Random)
    #: Talen ur taktikfilen. Standardvärdet är dagens spel.
    tal: Tal = field(default_factory=Tal)
    #: Undantagen ur taktikfilen, prövade i ordning före formeln.
    taktikregler: tuple[Taktikregel, ...] = ()
    #: Hur en tvingad bluffhöjning läggs: ``minsta`` eller ``trolig``.
    sätt_att_bluffa: str = "minsta"

    # -- Trons beroende av påståendenivån ----------------------------------
    def belief(
        self,
        claim: int,
        opponent_q: float | None = None,
        situation: str | None = None,
        kliv: int | None = None,
        tittade: bool = False,
    ) -> float:
        """Tron på att en syn vinner: hur ofta påståendet är falskt.

        Utan bedömning svarar tärningarna. Hur ofta når de inte upp till
        påståendet? Det är den enda bild som inte är en gissning om hur
        motståndaren väljer nivå — se ``docs/bluffbilden.md``.

        En bedömning flyttar tron mot bilden av motståndaren, och
        ``motståndarkoll`` är vikten: noll ger tärningarna, ett ger bilden fullt
        ut och däremellan en rak blandning av de två. Bilden i sig utgår från hur
        bordet brukar spela och går mot personen ju mer spelaren sett av hen.

        ``situation`` är hur påståendet restes. Vid :data:`OPENING` svarar inte
        tärningarna, för där är nivån ett fritt val: den som öppnar har tittat
        och kan säga sanningen gratis, så en bluff är bara möjlig om spelaren
        väljer den. Bilden är då talet ``antagen_bluffrisk_i_öppningen`` — hur ofta en öppning
        är en bluff — och ingen nivåstatistik flyttar den, för statistiken gäller
        nivåer och inte öppningar.

        ``kliv`` är hur många steg över det förra påståendet det står, alltså
        höjningens storlek, och ``tittade`` om den som höjde hade tittat. Den som
        måste bluffa tar helst minsta klivet, så en liten höjning är mer misstänkt
        än ett stort hopp — men bara när höjaren har tittat, för utan titt vet
        spelaren inte vad den kan säga. Se :meth:`_misstro`.
        """
        if situation == OPENING:
            return self.tal.antagen_bluffrisk_i_öppningen
        tärningar = CALL_ODDS[claim].p_win
        if kliv is not None and tittade:
            tärningar = self._misstro(claim, kliv, tärningar)
        if opponent_q is None:
            return tärningar
        koll = self.params.motståndarkoll
        return (1.0 - koll) * tärningar + koll * opponent_q

    def _misstro(self, claim: int, kliv: int, tärningar: float) -> float:
        """Tron på bluff, höjd för att höjningen var liten.

        Klivtalen sade lika mycket om alla höjningar. Det stämmer inte: att höja
        ett steg är den billigaste lögnen, medan ett stort hopp kostar, så bara
        det lilla klivet talar för bluff. Talet
        ``misstro_mot_små_höjningar`` är hur stor del av bluffarna som antas tas
        med små kliv, och andelen per kliv halveras för varje steg.

        Misstron kan bara höja tron, aldrig sänka den: resultatet är det högsta av
        den här tron och tärningarnas eget odds. Vid 0 blir de två lika, alltså
        exakt dagens spel.
        """
        m = self.tal.misstro_mot_små_höjningar
        if m <= 0.0 or kliv <= 0 or tärningar >= 1.0:
            return tärningar
        # Klivet mäts från det förra påståendet, så det är därifrån de möjliga
        # höjningarna räknas: lika många som det finns steg kvar uppåt.
        möjliga = min(len(rules.RANKING) - 1, rules.rank(claim) + kliv)
        vikter = sum(0.5**steg for steg in range(1, möjliga + 1))
        andel = 0.5**kliv / vikter
        exakt = outcome_probability(claim)
        bluff = tärningar * (m * andel + (1.0 - m) * exakt / (1.0 - tärningar))
        return max(bluff / (bluff + exakt), tärningar)

    def _situation(
        self,
        claim: int,
        lives: int,
        q: float,
        *,
        jag_sade: bool = False,
        vet_falskt: bool = False,
        vet_sant: bool = False,
        svar_kvar: int | None = None,
        tittade: bool = False,
    ) -> dict[str, float]:
        """Underlaget: namnen som en taktikregel får läsa. Tärningarna finns med
        flit inte med.

        ``jag sade påståendet`` och de två andra fakta om det egna påståendet är
        0 utanför varvslutet, för det är enda gången spelaren vet något om det.
        ``svar kvar i varvet`` och ``den som satte påståendet tittade`` är 0
        utanför svarsbesluten, för där finns ingen plats att tala om.
        """
        odds = CALL_ODDS[claim]
        return {
            "påståendet": claim,
            "liv": lives,
            "vinst": odds.l_win,
            "förlust": odds.l_lose,
            "vinstchans": odds.p_win,
            "styrka": _strength(claim),
            "nivå": q,
            "svar kvar i varvet": float(svar_kvar) if svar_kvar else 0.0,
            "den som satte påståendet tittade": 1.0 if tittade else 0.0,
            "jag sade påståendet": 1.0 if jag_sade else 0.0,
            "påståendet är falskt": 1.0 if vet_falskt else 0.0,
            "påståendet är sant": 1.0 if vet_sant else 0.0,
        }

    def egen_liv_vikt(self) -> float:
        """Hur tungt spelarens eget liv väger, alltså hur dyrt det känns att förlora.

        Försiktigheten sätter vikten: ett halvt liv för den orädda, ett och ett
        halvt för den försiktiga, och ett liv för den som står mittemellan. Ett
        liv väger alltså aldrig noll, och vikten växer med försiktigheten. Den
        läses i synen, i att skicka vidare och i att slå, så en försiktig spelare
        kräver mer av alla tre.
        """
        return 0.5 + self.params.försiktighet

    # -- Oförutsägbarhet ---------------------------------------------------
    def jitter(self) -> float:
        """Ett litet avvikelsebelopp som gör draget svårare att läsa.

        Agenten väljer inte slumpmässigt bland alternativen — det vore att kasta
        bort spelet. Den lägger i stället in ett litet inslag av slump i sina
        värderingar, så att två nästan lika bra drag ibland byts ut mot varandra.
        Taket är :data:`SLUMPMARGINAL` liv och nås vid oförutsägbarhet 1; med
        ``oförutsägbarhet = 0`` försvinner inslaget och agenten blir helt mekanisk.
        """
        if self.params.oförutsägbarhet <= 0.0:
            return 0.0
        return self.rng.uniform(-1.0, 1.0) * self.params.oförutsägbarhet * SLUMPMARGINAL

    # -- Beslut 3: syna eller skicka ------------------------------------
    def decide_call(
        self,
        claim: int,
        *,
        lives: int = 3,
        opponent_q: float | None = None,
        kliv: int | None = None,
        tittade: bool = False,
    ) -> Decision:
        """Ska agenten syna påståendet ``claim``? Agenten ser inte sina tärningar här.

        ``opponent_q`` är en motståndarspecifik bluffskattning (för läsande
        agenter). Utan den svarar tärningarna. ``motståndarkoll`` avgör hur
        tungt skattningen väger mot dem: noll ger tärningarna, ett ger
        skattningen.
        ``kliv`` och ``tittade`` är hur påståendet restes, och flyttar tron
        enligt :meth:`belief`.

        Synen tas när spelvärdet är positivt. Ett liv väger olika tungt för
        olika spelare: försiktigheten sätter vad spelarens eget liv är värt, så
        en försiktig spelare kräver mer av synen än en orädd.

        Den här metoden ser bara två val. Spelaren har tre — se
        :meth:`decide_response`, som även väger in att slå.
        """
        odds = CALL_ODDS[claim]
        q = self.belief(claim, opponent_q, kliv=kliv, tittade=tittade)
        ev = odds.ev_call(q, self.tal.värdet_av_annans_liv, self.egen_liv_vikt())
        if ev > 0.0:
            return Decision("syna", reason=f"P(vinst)={q:.2f}; EV={ev:+.3f} liv > 0")
        return Decision("skicka", reason=f"P(vinst)={q:.2f}; EV={ev:+.3f} liv < 0")

    # -- Beslut 3b: alla tre svar på ett påstående ------------------------------
    def decide_response(
        self,
        claim: int,
        *,
        lives: int = 3,
        opponent_q: float | None = None,
        situation: str | None = None,
        kliv: int | None = None,
        svar_kvar: int | None = None,
        tittade: bool = False,
    ) -> Decision:
        """Välj mellan att syna, skicka vidare och slå.

        Alla tre värderas som **mitt** spelvärde, så att de går
        att jämföra direkt. Det är skillnaden mot :meth:`decide_call`, som bara
        väger synen mot att lägga sig.

        - **Syna** — tärningarna avgör. Värdet är synens EV (samma som i
          :meth:`decide_call`).
        - **Skicka vidare** — påståendet står kvar men ansvaret flyttas till mig.
          Jag förlorar liv om tärningarna visar lägre än påståendet; annars förlorar
          nästa spelare som synar. Värdet är därför nollsummespelet ovanför
          påståendet, viktat med hur ofta påståendet synas.
        - **Slå** — jag skakar utan att titta och måste påstå högre. Vilket påstående det blir
          avgör :meth:`decide_raise`; det är samma påstående som motorn sedan spelar.
          Värdet är hållarvärdet för just det påståendet.

        Ingen av de tre tvingas fram. ``slå`` väljs bara när det slår båda
        andra, och alla tre värderas i samma mynt: spelarens egna liv, viktade
        med försiktigheten. ``oförutsägbarhet`` lägger ett litet inslag
        av slump i värdena, så nästan lika bra drag ibland byts ut. Varje svar
        drar sitt eget tal, så slumpen kan avgöra också mellan syna och slå.

        ``svar_kvar`` och ``tittade`` är platsen: hur många som kan svara innan
        bägaren går tillbaka till den som satte påståendet, och om den spelaren
        tittade. Utan ``svar_kvar`` räknas antagandet för en enda motståndare — det
        är vad spelaren vet när den inte ser sin plats.
        """
        odds = CALL_ODDS[claim]
        q = self.belief(claim, opponent_q, situation, kliv=kliv, tittade=tittade)

        for regel in self.taktikregler:
            if regel.stämmer(
                self._situation(claim, lives, q, svar_kvar=svar_kvar, tittade=tittade)
            ):
                return Decision(
                    regel.gör, reason=f"Taktikregel: {regel.text}", belief=q
                )

        call_ev = odds.ev_call(q, self.tal.värdet_av_annans_liv, self.egen_liv_vikt())

        hold_ev = self._hold_value(claim, q, svar_kvar=svar_kvar, tittade=tittade)

        options: list[tuple[str, int | None, float, float]] = [
            ("syna", None, call_ev, call_ev + self.jitter()),
            ("skicka", claim, hold_ev, hold_ev + self.jitter()),
        ]

        shake = self.decide_raise(claim)
        if shake.action == "slå" and shake.claim is not None:
            # Ett slag gör mig till den som bär påståendet, så platsen gäller även
            # slaget: spelarna fram till den förra bäraren kan syna innan bägaren
            # är tillbaka hos mig. Hela bordet syns inte här, för antalet spelare
            # finns inte i formeln (se docs/att-gora.md). Slaget sker utan titt.
            shake_ev = self._hold_value(
                shake.claim,
                self.belief(shake.claim, opponent_q),
                svar_kvar=svar_kvar,
                tittade=False,
            )
            options.append(("slå", shake.claim, shake_ev, shake_ev + self.jitter()))

        action, _, _, value = max(options, key=lambda opt: opt[3])
        return Decision(
            action,
            # Påståendet vid ett slag sätts av ``decide_raise``/``announce_shake``
            # efteråt; det ligger i alternativen, inte i beslutet.
            claim=None,
            # Värdena bakom valet ligger i ``options`` och ``value``. ``reason``
            # är spelarens egna ord, och en regelspelare har inga.
            reason="",
            options=[
                {
                    "action": name,
                    "claim": option_claim,
                    "base": round(base, 4),
                    "value": round(noisy, 4),
                }
                for name, option_claim, base, noisy in options
            ],
            value=round(value, 4),
            belief=round(q, 4),
        )

    def _hold_value(
        self,
        claim: int,
        q: float,
        *,
        svar_kvar: int | None = None,
        tittade: bool = False,
    ) -> float:
        """Mitt spelvärde av att bära påståendet ``claim``.

        Påståendet synas med en sannolikhet som beror på om det håller. Blir det
        synat vinner jag om påståendet håller — då förlorar synaren liv. Annars
        förlorar jag. Blir det inte synat händer ingenting i den här omgången.

        ``q`` är samma bild som synen döms med: hur ofta påståendet är falskt.
        Synarens liv vägs med ``värdet_av_annans_liv``, mitt eget med
        :meth:`egen_liv_vikt`, alltså det som försiktigheten sätter.

        Sannolikheterna kommer ur :meth:`_p_testad`. Bara nästa spelare kan
        fälla mig, så de två grenarna är lika — utom när nästa spelare är den
        som satte påståendet och hen har tittat.
        """
        odds = CALL_ODDS[claim]
        p_falskt, p_sant = self._p_testad(claim, svar_kvar=svar_kvar, tittade=tittade)
        # Synarens förlust är någon annans liv, min egen förlust är mitt.
        win = p_sant * (1.0 - q) * odds.l_lose * self.tal.värdet_av_annans_liv
        lose = p_falskt * q * odds.l_win * self.egen_liv_vikt()
        return win - lose

    def _p_testad(
        self,
        claim: int,
        *,
        svar_kvar: int | None = None,
        tittade: bool = False,
    ) -> tuple[float, float]:
        """Hur ofta påståendet blir synat, om det är falskt respektive sant.

        Bara nästa spelare kan fälla mig, så de två grenarna är lika — se
        :meth:`_p_called`. Undantaget är när nästa spelare är den som satte
        påståendet och hen har tittat: då vet hen svaret, synar ett falskt
        påstående alltid och ett sant aldrig. ``svar_kvar == 1`` är just det
        läget, och ``motståndarkoll`` avgör hur tungt det väger: den som inte
        tänker på de andra behandlar hen som vilken spelare som helst.
        """
        p = self._p_called(claim)
        if svar_kvar == 1 and tittade:
            vikt = self.params.motståndarkoll
            return (p + vikt * (1.0 - p), p * (1.0 - vikt))
        return (p, p)

    # -- Beslut 2: slå (ser tärningarna, om spelaren inte väljer bort det) ----
    def decide_raise(self, claim: int) -> Decision:
        """Vilket påstående ska agenten säga när den slår utan att titta, över ``claim``?

        Detta är **fintaktikens** väg: spelaren har valt bort titten och vet därför
        inte vad tärningarna visar, så varje påstående är en gissning. Den minsta
        lagliga höjningen är den säkraste (minst chans att tärningarna visar lägre).
        ``sätt_att_bluffa`` avgör hur påståendet läggs: ``minsta`` tar den säkra, och
        ``trolig`` drar ur tärningarnas fördelning över de lagliga påståendena —
        samma väg som en bluff i :meth:`decide_claim`. Då går ett slag utan titt
        inte att skilja från ett med.

        Grundtaktiken går i stället via :meth:`decide_claim`, som får de sedda
        tärningarna. Se :meth:`decide_shake`.
        """
        higher = rules.higher_options(claim)
        if not higher:
            return Decision("syna", reason="Inget högre påstående finns; enda svar är att syna.")
        # higher[0] är högst (Meier), higher[-1] är minsta höjning.
        if self.sätt_att_bluffa == "trolig":
            new_claim = self._tärningslik(higher)
        else:
            new_claim = higher[-1]
        return Decision("slå", claim=new_claim, reason=f"Slår till {rules.name(new_claim)}.")

    def avstår_titten(self) -> bool:
        """Slumpar fram om spelaren avstår titten. Chansen gäller varje höjning.

        Talet är ``oförutsägbarhet * andel_slag_utan_titt``, och det är samma i
        båda lägena: när bägaren gått ett helt varv och när spelaren slår på
        någon annans påstående. Vid oförutsägbarhet 0 dras inget slumptal alls.
        """
        chans = self.params.oförutsägbarhet * self.tal.andel_slag_utan_titt
        return chans > 0.0 and self.rng.random() < chans

    def decide_shake(self, claim: int) -> Decision:
        """Väljer spelaren att titta på de nya tärningarna när den slår?

        Att titta är det normala: reglerna låter spelaren lyfta på locket på sitt
        eget slag, och den som tittar kan lägga påståendet rätt. Att avstå är
        fintaktik. Det köper ingen information, men det gör påståendet svårt att
        läsa, och en syn går ändå hem om tärningarna visar påståendet eller högre.

        Reglerna tillåter samma val här som när bägaren gått ett helt varv, och
        chansen är densamma: :meth:`avstår_titten`. Den som öppnar en omgång har
        redan sett tärningarna, så där finns inget val.
        """
        if self.avstår_titten():
            return Decision("unseen", reason="Oförutsägbar profil: påstår utan att titta.")
        return Decision("titta", reason="Tittar på tärningarna.")

    # -- Beslut 1: första påståendet (ser tärningarna) -----------------------
    def decide_claim(
        self,
        shown: int,
        *,
        previous_claim: int | None = None,
    ) -> Decision:
        """Vilket påstående ska agenten säga när den sett tärningarna visa ``shown``?

        Spelaren säger vad tärningarna visar. Är det inte lagligt, för att ett
        högre påstående redan ligger, säger den minsta lagliga höjningen.

        En bluff är tvingad: den som inte kan säga sanningen måste ändå höja. Hur
        den läggs är ett val, och valet står i taktikfilen som ``sätt_att_bluffa``.
        ``minsta`` tar den minsta lagliga höjningen, den billigaste lögnen.
        ``trolig`` drar ur tärningarnas egen fördelning över de lagliga
        påståendena, alltså samma fördelning som en ärlig höjning har, och då går
        bluffen inte att skilja från sanningen på klivets storlek.

        Den ärliga säger alltid vad tärningarna visar. Den behöver inte dölja
        något, för det är bluffen som ska se ut som den. Meier är inget undantag:
        med ``trolig`` kan en bluff landa på Meier lika väl som på något annat
        tärningslikt påstående. Se ``docs/agent-model.md``.

        ``previous_claim`` är påståendet som ligger när spelaren måste höja. Utan det
        valde agenten påståenden som om bordet var tomt, och motorn fick sedan tyst
        skriva om påståendet till minsta lagliga höjning. Här väljer agenten i stället
        bland de lagliga påståendena direkt, så att påståendet den säger är dess eget.
        """
        legal = legality.legal_claims(shown=shown, previous_claim=previous_claim)
        if not legal:
            raise ValueError(f"Inget lagligt påstående över {rules.name(previous_claim)}")

        # ``shown`` när det är lagligt, annars minsta lagliga höjning (``legal[-1]``
        # är svagast, alltså den minsta höjningen över ``previous_claim``).
        safe = shown if shown in legal else legal[-1]
        # Vid en öppning är varje påstående lagligt, så den som öppnar säger
        # sanningen. Annars är det bara en bluff när tärningarna inte räcker till.
        if shown in legal:
            claim = safe
        elif self.sätt_att_bluffa == "trolig":
            claim = self._tärningslik(legal)
        else:
            claim = legal[-1]
        if claim == shown:
            reason = f"Visar {rules.name(shown)}; påstår {rules.name(shown)}."
        elif self.sätt_att_bluffa == "trolig":
            reason = (
                f"Visar {rules.name(shown)}; säger {rules.name(claim)} "
                "som en ärlig höjning skulle kunna göra."
            )
        else:
            reason = (
                f"Visar {rules.name(shown)}; säger {rules.name(claim)}, "
                "den billigaste lögnen."
            )
        return Decision("påstå", claim=claim, reason=reason)

    def _tärningslik(self, legal: list[int]) -> int:
        """Ett påstående draget ur tärningarnas egen fördelning över ``legal``.

        Det är fördelningen en ärlig höjning har, alltså den ett tärningskast
        självt skulle ge. Ett påstående därifrån går inte att skilja från
        sanningen på storleken.
        """
        return self.rng.choices(
            legal, weights=[OUTCOME_P[v] for v in legal], k=1
        )[0]

    def _p_called(self, claim: int) -> float:
        """Speltaktikens antagande: så ofta synar **nästa** spelare påståendet.

        Bara nästa spelare kan fälla mig. Skickar jag vidare tar hen över
        ansvaret för påståendet, och då är det hen som betalar om en senare
        spelare synar. Platsen i varvet spelar därför ingen roll, och antalet
        som kan svara vägs inte in: talet gäller en spelare.

        Risken följer hur ofta påståendet är falskt enligt tärningarna. Det är
        den bild en synare utan egna tärningar har av påståendet, alltså också
        det rimliga antagandet om hur ofta hen synar. Det lägsta påståendet, 31,
        kan tärningarna aldrig visa mindre än, så där är risken alltid noll.

        ``justering_av_risken_att_bli_synad`` flyttar kurvan. Noll lämnar den vid tärningarnas
        egen sannolikhet. Under noll dras den ner linjärt, så att −1 ger noll.
        Över noll lyfts den mot ett, men aldrig förbi: ett påstående som nästan
        alltid är falskt synas hur som helst, och då gör justeringen nästan
        ingen skillnad.
        """
        falskt = CALL_ODDS[claim].p_win
        justering = self.tal.justering_av_risken_att_bli_synad
        if justering >= 0.0:
            return falskt * (1.0 + justering * (1.0 - falskt))
        return falskt * (1.0 + justering)

    # -- Beslut 4: fullt varv utan syn (titta eller inte titta) ------------------
    def decide_full_lap(self, claim: int) -> Decision:
        """Titta på de nya tärningarna eller påstå utan att titta? Fattas utan att titta.

        Att titta är tryggare: då kan spelaren påstå något tärningarna faktiskt
        bär. Att påstå utan att titta döljer informationen för bordet. En försiktig spelare
        väljer det trygga, en oförutsägbar väljer ibland det som inte går att läsa.

        Vid Meier finns inget att välja: motorn ser att inget högre påstående finns
        och slår om i stället, så metoden frågas aldrig där.
        """
        if self.avstår_titten():
            return Decision("unseen", reason="Oförutsägbar profil: påstår utan att titta.")
        return Decision("titta", reason="Försiktig profil: tittar på tärningarna.")

    # -- Beslut 4b: bägaren tillbaka efter ett helt varv (syna eller höja) -------
    def decide_lap_end(
        self,
        claim: int,
        *,
        lives: int = 3,
        knows_false: bool | None = None,
    ) -> Decision:
        """Bägaren har gått ett helt varv tillbaka: ska den som satte påståendet syna?

        Den som satte påståendet vet om det var sant, utom när det lades utan att
        titta. ``knows_false`` är ``True`` när spelaren vet att påståendet är
        falskt, ``False`` när den vet att det är sant, och ``None`` när den inte
        vet. Bilden ``q`` är då ett tal, inte en gissning: 1, 0, eller
        tärningarnas egen sannolikhet.

        Att syna kostar ingenting när påståendet är falskt. Efter ett helt varv är
        det den som skickade vidare sist som bär påståendet, så vinsten är någon
        annans liv, viktat med ``värdet_av_annans_liv``, och förlusten är mitt eget,
        viktat med försiktigheten. Samma tröskel som i :meth:`decide_call`
        gäller: synen tas när värdet är positivt.
        """
        odds = CALL_ODDS[claim]
        # Formeln vet inte vad spelaren vet. Den räknar med tärningarnas egen
        # sannolikhet, och kunskapen bor i taktikreglerna, som prövas först.
        q = odds.p_win

        situation = self._situation(
            claim,
            lives,
            q,
            jag_sade=True,
            vet_falskt=knows_false is True,
            vet_sant=knows_false is False,
        )
        for regel in self.taktikregler:
            if regel.gör in legality.lap_end_choices(claim=claim) and regel.stämmer(situation):
                return Decision(regel.gör, reason=f"Taktikregel: {regel.text}", belief=q)

        if knows_false is True:
            kunskap = "Jag vet att påståendet är falskt"
        elif knows_false is False:
            kunskap = "Jag vet att påståendet är sant"
        else:
            kunskap = f"Jag lade påståendet utan att titta; P(falskt)={q:.2f}"

        ev = odds.ev_call(q, self.tal.värdet_av_annans_liv, self.egen_liv_vikt())
        if ev > 0.0:
            return Decision(
                "syna", reason=f"{kunskap}; synen ger EV={ev:+.3f} liv > 0", belief=q
            )
        return Decision(
            "slå", reason=f"{kunskap}; synen ger EV={ev:+.3f} liv < 0", belief=q
        )
