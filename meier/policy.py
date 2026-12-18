"""Regelstyrd policy-kärna för Meier.

Den här modulen är ryggraden i regelspelaren (se ``docs/agent-model.md``).
Den räknar fram ett drag ur speltillståndet och agentens parametrar.

Policyn styr bara när ingen LLM finns: ``axel`` spelar alltid så, och
alla roller spelar så när en serie körs med ``with_llm=False``. Finns en
LLM-klient är det modellen som fattar besluten
(:class:`~meier.agents.strategic.StrategicAgent`), och då anropas policyn inte
alls. Profilens parametrar följer ändå med: de beskrivs som profil i
systemprompten, och ``opponent_profiling`` styr hur motståndarhistoriken vägs in.

Slumpen i spelarens egna val är liten och styrs av ``unpredictability``.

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
from .taktik import Tal, Undantag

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

    Proxy för hur attraktivt ett påstående är att syna: ju högre påstående, desto billigare
    är synen och desto oftare syns den (empiriskt: Meier 46 %, 66 46 %, låga påståenden
    aldrig).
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
    ``q_star`` – minsta bluff-sannolikhet där synen ger positivt livsöverskott.

    ``annans_liv`` är vad en motståndares liv väger mot ett eget. Bara spelarens
    egna liv kan slå ut spelaren, så vinstsidan räknas ned med vikten.
    """

    claim: int
    p_win: float  # P(tärningarna visar lägre än påståendet) — synaren vinner
    l_win: float
    l_lose: float

    def q_star(self, annans_liv: float = 1.0) -> float:
        """Minsta bluff-tro där synen ger positivt livsöverskott."""
        denom = annans_liv * self.l_win + self.l_lose
        return self.l_lose / denom if denom else 1.0

    def ev_call(self, q: float, annans_liv: float = 1.0) -> float:
        """Förväntat livsöverskott för synaren, givet blufftron ``q``.

        Positivt värde betyder att synen är lönsam i förväntade liv.
        """
        return q * annans_liv * self.l_win - (1.0 - q) * self.l_lose

    def call_is_profitable(self, q: float, annans_liv: float = 1.0) -> bool:
        return self.ev_call(q, annans_liv) > 0.0


def _call_odds(claim: int) -> CallOdds:
    lo = [v for v in rules.RANKING if rules.compare(v, claim) < 0]   # synaren vinner
    hi = [v for v in rules.RANKING if rules.compare(v, claim) >= 0]  # synaren förlorar
    p_lo = sum(OUTCOME_P[v] for v in lo)
    p_hi = sum(OUTCOME_P[v] for v in hi)
    l_win = sum(lives_lost(claim, v) * OUTCOME_P[v] for v in lo) / p_lo if p_lo else 0.0
    l_lose = sum(lives_lost(claim, v) * OUTCOME_P[v] for v in hi) / p_hi if p_hi else 0.0
    return CallOdds(claim=claim, p_win=p_lo, l_win=l_win, l_lose=l_lose)


#: CallOdds för varje giltigt påstående. Beräknas en gång.
CALL_ODDS: dict[int, CallOdds] = {value: _call_odds(value) for value in rules.RANKING}


# -- Agentens parametrar -----------------------------------------------------

@dataclass(frozen=True)
class AgentParams:
    """En agents beteendeprofil: fyra oberoende dimensioner på skalan 0–1.

    ``caution``            – hur gärna agenten undviker risk och låter andra ta
                             besluten. Hög försiktighet höjer tröskeln för att syna.
    ``statistics_trust``   – hur mycket agenten styr sina beslut av sannolikheter.
                             Noll betyder en enda fast tro; ett betyder fullt ut
                             den påståendespecifika tabellen.
    ``unpredictability``   – hur mycket agenten varierar sitt spel för att vara
                             svår att läsa.
    ``opponent_profiling`` – hur mycket motståndarnas tidigare beteende får
                             styra.

    Bluffandet är **inte** en parameter. I Meier måste man höja över det som
    står, och då blir en del påståenden bluffar vad man än vill. Bluffen är ett
    nödvändigt ont i spelet, inte en egenskap hos profilen att skruva på.
    Storleken på höjningen är däremot ett val, och ``unpredictability`` styr hur
    väl den döljs: se :meth:`BasePolicy._hide_raise`.
    """

    caution: float = 0.5
    statistics_trust: float = 0.5
    unpredictability: float = 0.2
    opponent_profiling: float = 0.0

    def __post_init__(self) -> None:
        for name in ("caution", "statistics_trust", "unpredictability", "opponent_profiling"):
            v = getattr(self, name)
            if not 0.0 <= v <= 1.0:
                raise ValueError(f"{name} måste vara mellan 0 och 1, fick {v}")


#: Spelarna och deras egna profiler bor i ``meier/agents/roster.py``.
#: Parametrarna är den enda platsen profilen får bo — inte i ett namn. Se
#: registret för värdena och motiveringen.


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
    #: De alternativ policyn vägde, med sitt förväntade livsöverskott. ``value``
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

    ``rng`` styr bara hur mycket agenten varierar sitt spel
    (``unpredictability``). Varje policy får en egen slumptalare.
    """

    params: AgentParams = field(default_factory=AgentParams)
    q: float = START_BLUFF_LEVEL
    rng: random.Random = field(default_factory=random.Random)
    #: Talen ur taktikfilen. Standardvärdet är dagens spel.
    tal: Tal = field(default_factory=Tal)
    #: Undantagen ur taktikfilen, prövade i ordning före formeln.
    undantag: tuple[Undantag, ...] = ()

    # -- Trons beroende av påståendenivån ----------------------------------
    def belief(
        self,
        claim: int,
        opponent_q: float | None = None,
        situation: str | None = None,
        kliv: int | None = None,
    ) -> float:
        """Tron på att en syn vinner: hur ofta påståendet är falskt.

        Utan bedömning svarar tärningarna. Hur ofta når de inte upp till
        påståendet? Det är den enda bild som inte är en gissning om hur
        motståndaren väljer nivå — se ``docs/bluffbilden.md``.

        En bedömning flyttar bilden mot vad spelaren sett vid bordet, och
        ``statistics_trust`` avgör hur tungt den väger: 0 ger tärningarna, 1 ger
        bedömningen fullt ut.

        ``situation`` är hur påståendet restes. Vid :data:`OPENING` svarar inte
        tärningarna, för där är nivån ett fritt val: den som öppnar har tittat
        och kan säga sanningen gratis, så en bluff är bara möjlig om spelaren
        väljer den. Bilden är då talet ``bluff_oppning`` — hur ofta en öppning
        är en bluff — och ingen nivåstatistik flyttar den, för statistiken gäller
        nivåer och inte öppningar.

        ``kliv`` är hur många steg över det förra påståendet det står, alltså
        höjningens storlek. Den som måste bluffa tar minsta klivet, så ett litet
        kliv talar för bluff och ett stort för sanning. Kurvan ``klivkurva``
        säger hur mycket, och ``klivvikt`` hur tungt den väger mot resten.
        Vikten 0 betyder att klivet inte används.
        """
        if situation == OPENING:
            return self.tal.bluff_oppning
        tärningar = CALL_ODDS[claim].p_win
        if opponent_q is None:
            q = tärningar
        else:
            weight = self.params.statistics_trust
            q = weight * opponent_q + (1.0 - weight) * tärningar
        vikt = self.tal.klivvikt
        if kliv is None or vikt <= 0.0:
            return q
        return vikt * self.tal.klivkurva(kliv) + (1.0 - vikt) * q

    def _situation(self, claim: int, lives: int, q: float) -> dict[str, float]:
        """Namnen som ett undantag får läsa. Tärningarna finns med flit inte med."""
        odds = CALL_ODDS[claim]
        return {
            "påståendet": claim,
            "liv": lives,
            "vinst": odds.l_win,
            "förlust": odds.l_lose,
            "vinstchans": odds.p_win,
            "styrka": _strength(claim),
            "nivå": q,
        }

    def inertia(self) -> float:
        """Försprånget en syn får. ``caution`` minskar det, alltså synas mindre."""
        return self.tal.synförsprång + self.tal.synförsprång_per_försiktighet * (
            0.5 - self.params.caution
        )

    # -- Oförutsägbarhet ---------------------------------------------------
    def jitter(self) -> float:
        """Ett litet avvikelsebelopp som gör draget svårare att läsa.

        Agenten väljer inte slumpmässigt bland alternativen — det vore att kasta
        bort spelet. Den lägger i stället in ett litet inslag av slump i sina
        värderingar, så att två
        nästan lika bra drag ibland byts ut mot varandra. Med
        ``unpredictability = 0`` försvinner inslaget och agenten blir helt mekanisk.
        """
        if self.params.unpredictability <= 0.0:
            return 0.0
        return (
            self.rng.uniform(-1.0, 1.0)
            * self.params.unpredictability
            * self.tal.svaj_i_liv
        )

    # -- Beslut 3: syna eller skicka ------------------------------------
    def decide_call(
        self,
        claim: int,
        *,
        lives: int = 3,
        opponent_q: float | None = None,
        kliv: int | None = None,
    ) -> Decision:
        """Ska agenten syna påståendet ``claim``? Agenten ser inte sina tärningar här.

        ``opponent_q`` är en motståndarspecifik bluffskattning (för läsande
        agenter). Utan den används bordets inlärda nivå, blandad med
        utgångsvärdet enligt ``statistics_trust``. ``kliv`` är höjningens storlek,
        och flyttar tron enligt :meth:`belief`.

        Synen avgörs av det förväntade livsöverskottet, med en liten
        tröghetströskel: att skicka vidare ger noll chans att vinna omgången, så
        en syn som nästan går jämnt upp är värd att ta.

        Den här metoden ser bara två val. Spelaren har tre — se
        :meth:`decide_response`, som även väger in att slå.
        """
        odds = CALL_ODDS[claim]
        q = self.belief(claim, opponent_q, kliv=kliv)
        ev = odds.ev_call(q, self.tal.annans_liv_vikt)
        # En syn är bara värd att ta om livsöverskottet är klart positivt. En syn
        # som ligger nära break-even är ett lotteri om livet, och i Meier är det
        # *att överleva* som räknas — inte att vinna enskilda omgångar. Tröskeln
        # ``inertia`` gör agenten konservativ, och ``caution`` höjer den.
        inertia = self.inertia()
        if ev > -inertia:
            return Decision(
                "syna",
                reason=f"P(vinst)={q:.2f}; EV={ev:+.3f} liv > −{inertia:.3f}",
            )
        return Decision(
            "skicka",
            reason=f"P(vinst)={q:.2f}; EV={ev:+.3f} liv < −{inertia:.3f}",
        )

    # -- Beslut 3b: alla tre svar på ett påstående ------------------------------
    def decide_response(
        self,
        claim: int,
        *,
        lives: int = 3,
        opponent_q: float | None = None,
        situation: str | None = None,
        kliv: int | None = None,
    ) -> Decision:
        """Välj mellan att syna, skicka vidare och slå.

        Alla tre värderas som **mitt** förväntade livsöverskott, så att de går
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
        andra, och ``syna`` behåller sin tröghetströskel så att en syn nära
        break-even inte blir ett lotteri om livet. ``unpredictability`` lägger
        ett litet inslag av slump i värdena, så nästan lika bra drag ibland byts ut.
        """
        odds = CALL_ODDS[claim]
        q = self.belief(claim, opponent_q, situation, kliv=kliv)

        for regel in self.undantag:
            if regel.stämmer(self._situation(claim, lives, q)):
                return Decision(
                    regel.gör, reason=f"Undantag: {regel.text}", belief=q
                )

        call_ev = odds.ev_call(q, self.tal.annans_liv_vikt)
        inertia = self.inertia()
        noise = self.jitter()

        hold_ev = self._hold_value(claim, q)

        options: list[tuple[str, int | None, float, float]] = [
            ("syna", None, call_ev + inertia, call_ev + inertia + noise),
            ("skicka", claim, hold_ev, hold_ev - noise),
        ]

        shake = self.decide_raise(claim)
        if shake.action == "slå" and shake.claim is not None:
            shake_ev = self._hold_value(shake.claim, self.belief(shake.claim, opponent_q))
            options.append(("slå", shake.claim, shake_ev, shake_ev + noise))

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

    def _hold_value(self, claim: int, q: float) -> float:
        """Mitt förväntade livsöverskott av att bära påståendet ``claim``.

        Påståendet synas med sannolikheten ``p_called``. Blir det synat vinner jag
        om påståendet håller — då förlorar synaren liv. Annars förlorar jag. Blir
        det inte synat händer ingenting i den här omgången.

        ``q`` är samma bild som synen döms med: hur ofta påståendet är falskt.
        Synarens liv vägs med ``annans_liv_vikt``, mitt eget med full vikt.
        """
        odds = CALL_ODDS[claim]
        p_called = self._p_called(claim)
        # Synarens förlust är någon annans liv, min egen förlust är mitt.
        win = (1.0 - q) * odds.l_lose * self.tal.annans_liv_vikt
        lose = q * odds.l_win
        return p_called * (win - lose)

    # -- Beslut 2: slå (ser tärningarna, om spelaren inte väljer bort det) ----
    def decide_raise(self, claim: int) -> Decision:
        """Vilket påstående ska agenten säga när den slår utan att titta, över ``claim``?

        Detta är **fintaktikens** väg: spelaren har valt bort titten och vet därför
        inte vad tärningarna visar. Den minsta lagliga höjningen är då säkrast
        (minst chans att tärningarna visar lägre). En oförutsägbar agent hoppar
        ibland högre ändå, just för att den inte ska gå att läsa.

        Grundtaktiken går i stället via :meth:`decide_claim`, som får de sedda
        tärningarna. Se :meth:`decide_shake`.
        """
        higher = rules.higher_options(claim)
        if not higher:
            return Decision("syna", reason="Inget högre påstående finns; enda svar är att syna.")
        # higher[0] är högst (Meier), higher[-1] är minsta höjning.
        steps = 0
        if self.params.unpredictability > 0.0:
            if self.rng.random() < self.params.unpredictability:
                steps = self.rng.randint(1, len(higher) - 1) if len(higher) > 1 else 0
        new_claim = higher[-(steps + 1)]
        return Decision("slå", claim=new_claim, reason=f"Slår till {rules.name(new_claim)}.")

    def decide_shake(self, claim: int) -> Decision:
        """Väljer spelaren att titta på de nya tärningarna när den slår?

        Att titta är det normala: reglerna låter spelaren lyfta på locket på sitt
        eget slag, och den som tittar kan lägga påståendet rätt. Att avstå är
        fintaktik. Det köper ingen information, men det gör påståendet svårt att
        läsa, och en syn går ändå hem om tärningarna visar påståendet eller högre.

        Grundtaktiken väljer alltid titten. Det håller referensen enkel och
        begriplig: fintaktiken hör till de profiler som uttryckligen har
        ``unpredictability``.
        """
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

        Undantaget är oförutsägbarheten. Utan den avslöjar storleken på höjningen
        handen: den som måste bluffa tar alltid minsta klivet, och den som säger
        sanningen hoppar till sina tärningar. :meth:`_hide_raise` drar båda fallen
        mot mitten, så att en bluff och en ärlig höjning ser likadana ut. Vid
        oförutsägbarhet 0 gäller det gamla: sanningen, eller minsta klivet när
        regeln tvingar fram en osanning.

        Meier är inget undantag. Den som har Meier och vill dölja handen säger
        ibland mindre, som alla andra, och betalar då med den vinst hen hade gjort
        om påståendet blivit synat. Se ``docs/agent-model.md``.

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
        # Trolig höjning gäller bara höjningen. Öppningen har inget kliv att utgå
        # från, och där finns ingen tvingad bluff: den som öppnar kan alltid säga
        # sanningen.
        if previous_claim is None:
            claim = safe
        else:
            claim = self._hide_raise(shown=shown, legal=legal, safe=safe)
        if claim == safe:
            reason = f"Visar {rules.name(shown)}; påstår {rules.name(safe)}."
        elif claim == legal[-1]:
            reason = (
                f"Visar {rules.name(shown)}; säger {rules.name(claim)} "
                "för att inte gå att genomskåda."
            )
        else:
            reason = (
                f"Visar {rules.name(shown)}; säger {rules.name(claim)} "
                "som en ärlig höjning skulle kunna göra."
            )
        return Decision("påstå", claim=claim, reason=reason)

    def _hide_raise(self, *, shown: int, legal: list[int], safe: int) -> int:
        """Gör höjningens storlek svårare att genomskåda, i takt med oförutsägbarheten.

        Två ytterlägen. Den som måste bluffa säger minsta klivet, för det är
        billigast. Den som säger sanningen hoppar till sina tärningar, för det är
        sant. Skillnaden mellan lägena är hela läckan: ett kliv blir ett tecken på
        bluff och ett stort hopp ett tecken på sanning.

        Båda dras därför mot samma mitt, med sannolikheten ``unpredictability / 2``:
        bluffaren tar ett tärningslikt tal i stället för minsta klivet, och den
        ärliga tar minsta klivet i stället för sina tärningar. Ett tärningslikt tal
        dras ur utfalls-fördelningen, villkorad på de lagliga påståendena — alltså
        precis den fördelning en ärlig höjning har, Meier inräknad.

        Hälften är den enda andel som gör de två lika vid 1. Då ger den ärliga
        ``0,5 · minsta + 0,5 · tärningarna`` och bluffaren ``0,5 · minsta + 0,5 ·
        tärningslikt``, och tärningarna *är* det tärningslika. Vid 0 är skillnaden
        som störst, alltså dagens beteende.
        """
        u = self.params.unpredictability
        if u <= 0.0:
            return safe
        if self.rng.random() >= u / 2.0:
            return safe
        if shown in legal:
            return legal[-1]
        vikter = [OUTCOME_P[v] for v in legal]
        return self.rng.choices(legal, weights=vikter, k=1)[0]

    def _p_called(self, claim: int) -> float:
        """Uppskattad sannolikhet att ett påstående blir synat.

        Fryst heuristik, kalibrerad mot empirin: högre påståenden synas oftare eftersom
        de är billigare att syna (synaren vinner oftare). Talen är två ändpunkter —
        chansen för det lägsta påståendet och för Meier — och däremellan vägs de
        linjärt. Låga påståenden synas sällan men aldrig *aldrig*; utan ett golv ser
        ett lågt påstående ut att vara gratis att bära, och agenten underskattar risken.
        """
        lägst = self.tal.synchans_lägst
        return lägst + (self.tal.synchans_högst - lägst) * _strength(claim)

    # -- Beslut 4: fullt varv utan syn (titta eller inte titta) ------------------
    def decide_full_lap(self, claim: int) -> Decision:
        """Titta på de nya tärningarna eller påstå utan att titta? Fattas utan att titta.

        Att titta är tryggare: då kan spelaren påstå något tärningarna faktiskt
        bär. Att påstå utan att titta döljer informationen för bordet. En försiktig spelare
        väljer det trygga, en oförutsägbar väljer ibland det som inte går att läsa.
        """
        if not rules.higher_options(claim):
            return Decision("syna", reason="Meier är högst; kan inte höja.")
        if self.params.unpredictability > 0.0:
            andel = self.params.unpredictability * self.tal.avstå_titt_andel
            if self.rng.random() < andel:
                return Decision("unseen", reason="Oförutsägbar profil: påstår utan att titta.")
        return Decision("titta", reason="Försiktig profil: tittar på tärningarna.")
