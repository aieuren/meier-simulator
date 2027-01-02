"""Interaktiv spelsession för Meier – ett fullt flöde fram till en syn.

Flera oberoende agenter spelar mot varandra, steg för steg. Slumpen avgör
ordningen på spelarna och vem som börjar. Varje svar sparas i en logg med
tärningsutfallet, vem som svarade och vad spelaren svarade.

Flödet följer reglerna:

1. Första spelaren slår och **tittar i smyg** – säger sanningen, ett högre eller
   ett lägre resultat.
2. Nästa spelare väljer **Slå** (skakar bägaren på nytt och säger ett högre påstående),
   **Syna** (lyfter locket) eller **Skicka vidare** (samma påstående).
3. När bägaren kommer ett helt varv tillbaka till den som påstod måste denne höja.
   Är påståendet Meier får spelaren i stället slå om och börja en ny omgång. Tre
   sådana varv i rad, utan att något liv förloras, avbryter matchen
   (``MAX_MEIER_LAPS_IN_A_ROW``).
4. Vid en syn lyfts locket: visar tärningarna lägre än påståendet förlorar den
   spelare som ansvarar för påståendet (den som sa det senast, eller skickade vidare
   och därmed tog över ansvaret) ett liv, annars den som synade. Meier kostar
   dubbelt. Den som förlorar livet loggas som en egen rad.

Sessionen är grindad: varje steg (ett tärningsslag, en höjning eller ett svar)
måste bekräftas innan nästa steg sker. Det gör det lätt att kontrollera att
allt fungerar. ``run_to_round_end`` kör fram till omgångens slut och
``run_to_call`` kör hela flödet fram till en syn på en gång.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field, replace

from . import rules
from .agents.player import MeierPlayerAgent
from .opponents import OpponentTracker
from .policy import OPENING
from .tableview import TableEvent, TableView

#: Hur många Meier-omgångar i rad, utan att något liv förloras, en match får
#: spelas innan simulatorn avbryter den.
#:
#: Regeln hör till maskinbordet och inte till spelet. Vid ett riktigt bord tar
#: tålamodet slut och någon synar till sist; två mekaniska taktiker kan i
#: stället låta ett Meier-påstående gå varv efter varv, eftersom ingen av dem
#: behöver bestämma sig för att gå hem. Tre varv i rad utan livsförlust är
#: gränsen där fler varv inte ger bordet någon ny information.
MAX_MEIER_LAPS_IN_A_ROW = 3


@dataclass
class LogEntry:
    """En rad i loggen.

    Tre slag av rader:

    - ``kind == "roll"``: ett tärningsutfall (indata). Ingen spelare har svarat
      än. Detta är steget där OK-knappen hör hemma.
    - ``kind == "action"``: en spelares svar – ett påstående (efter titt eller
      utan att titta), ett slag, en syn eller ett skickande.
    - ``kind == "life"``: någon har förlorat ett (eller två) liv efter en syn.
      Raden ligger direkt efter synen och visar hur många liv som är kvar.
    - ``kind == "lap"``: ett Meier-påstående gick ett helt varv utan syn.
      Ingen spelare agerar. Raden stänger omgången och visar vilka som avstod
      från att syna; inga liv förloras.
    - ``kind == "game_over"``: matchen är slut och en vinnare står kvar. Sista
      raden i loggen. ``winner_name`` och ``winner_role`` anger vinnaren.
    - ``kind == "abort"``: matchen avbröts av simulatorn, inte av en syn. Tre
      Meier-omgångar i rad utan livsförlust är det enda skälet i dag. Sista
      raden i loggen, och ingen vinner.
    """

    kind: str  # "roll", "action", "life", "lap", "game_over" eller "abort"
    round: int
    dice: tuple[int, int]
    shown: int
    action: str = "påstå"  # "påstå", "slå", "skicka", "syna", "höja", "liv", "slut"
    player: str | None = None  # rollens nyckel (endast action/life)
    player_name: str | None = None
    claim: int | None = None  # sagt påstående (endast action)
    truth: bool = False
    line: str = ""
    reasoning: str = ""
    previous_claim: int | None = None
    accepted_claim: int | None = None  # påståendet spelaren svarar på (slå/skicka/syna)
    proposed: int | None = None  # rått påstående från modellen
    corrected: bool = False  # korrigerades påståendet?
    unseen: bool = False  # slog spelaren bägaren på nytt (fick inte lyfta locket)?
    choice_line: str = ""  # vid ett fullt varv: replik för valet att titta eller inte
    choice_reasoning: str = ""  # vid ett fullt varv: motivering för valet
    lives_lost: int = 0  # antal förlorade liv (endast life)
    lives_left: int | None = None  # kvarvarande liv (endast life)
    actor_lives: int | None = None  # den agerandes liv vid tillfället (analys)
    active_players: int | None = None  # antal spelare kvar vid tillfället (analys)
    caller_loses: bool | None = None  # vid syn: förlorade den som synade? (analys)
    holder_name: str | None = None  # vid syn: den som ansvarar för påståendet (analys)
    passes: int = 0  # vid lap: hur många som skickade vidare i stället för att syna
    declined: list[str] = field(default_factory=list)  # vid lap: vilka de var
    winner_name: str | None = None  # vid game_over: vinnarens namn
    winner_role: str | None = None  # vid game_over: vinnarens rollnyckel
    laps_in_a_row: int | None = None  # vid abort: hur många Meier-varv som tog oss dit
    reroll: bool = False  # vid roll: bägaren skakas om (inte omgångens första slag)
    #: Vid syn eller höja: bägaren hade gått ett helt varv tillbaka till den som
    #: satte påståendet, så det var spelarens eget påstående som avgjordes.
    lap_end: bool = False
    #: Vid ett fullt varv: visste spelaren att påståendet var falskt? Tomt när
    #: påståendet lades utan att titta — då fanns ingen kunskap att agera på.
    knew_false: bool | None = None
    # -- Vad raden visar ----------------------------------------------------
    # Loggen är delad i två: det en åskådare vid bordet ser och hör (``public``)
    # och det bara spelaren – och den som läser loggen – ser (``internal``).
    public: str = ""
    internal: list[str] = field(default_factory=list)
    standings: list[dict] | None = None  # livsställning direkt efter en syn (life)
    # -- Beslutsunderlag (regelspelare) --------------------------------------
    situation: str = ""  # hur påståendet restes ("öppning", "tittad", ...)
    options: list[dict] | None = None  # alternativen med sitt väntevärde
    belief: float | None = None  # tron på att synen vinner, som låg bakom
    best_value: float | None = None  # högsta väntevärdet bland alternativen
    best_action: str | None = None  # draget med högst väntevärde
    noise_cost: float | None = None  # vad oförutsägbarheten kostade i väntevärde

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "round": self.round,
            "dice": list(self.dice),
            "shown": self.shown,
            "shown_name": rules.name(self.shown),
            "action": self.action,
            "player": self.player,
            "player_name": self.player_name,
            "claim": self.claim,
            "claim_name": rules.name(self.claim) if self.claim is not None else None,
            "truth": self.truth,
            "bluff": (not self.truth) if self.claim is not None else None,
            "line": self.line,
            "reasoning": self.reasoning,
            "previous_claim": self.previous_claim,
            "previous_claim_name": rules.name(self.previous_claim)
            if self.previous_claim is not None
            else None,
            "accepted_claim": self.accepted_claim,
            "accepted_claim_name": rules.name(self.accepted_claim)
            if self.accepted_claim is not None
            else None,
            "proposed": self.proposed,
            "corrected": self.corrected,
            "unseen": self.unseen,
            "choice_line": self.choice_line,
            "choice_reasoning": self.choice_reasoning,
            "lives_lost": self.lives_lost,
            "lives_left": self.lives_left,
            "actor_lives": self.actor_lives,
            "active_players": self.active_players,
            "caller_loses": self.caller_loses,
            "holder_name": self.holder_name,
            "passes": self.passes,
            "declined": list(self.declined),
            "winner_name": self.winner_name,
            "winner_role": self.winner_role,
            "laps_in_a_row": self.laps_in_a_row,
            "reroll": self.reroll,
            "lap_end": self.lap_end,
            "knew_false": self.knew_false,
            "public": self.public,
            "internal": list(self.internal),
            "standings": self.standings,
            "situation": self.situation,
            "options": self.options,
            "belief": self.belief,
            "best_value": self.best_value,
            "best_action": self.best_action,
            "noise_cost": self.noise_cost,
        }


@dataclass
class CallResult:
    """Utfallet av en syn."""

    claim: int
    shown: int
    caller: str
    claimer: str  # den som satte påståendet
    holder: str  # den som är ansvarig för påståendet (kan ha skickat vidare)
    caller_loses: bool
    loser: str  # namn på den som förlorar liv
    lives: int  # antal förlorade liv
    reasoning: str = ""  # synarens motivering
    line: str = ""  # synarens replik

    def to_dict(self) -> dict:
        return {
            "claim": self.claim,
            "claim_name": rules.name(self.claim),
            "shown": self.shown,
            "shown_name": rules.name(self.shown),
            "caller": self.caller,
            "claimer": self.claimer,
            "holder": self.holder,
            "caller_loses": self.caller_loses,
            "loser": self.loser,
            "lives": self.lives,
            "reasoning": self.reasoning,
            "line": self.line,
        }


def decision_fields(decision) -> dict:
    """Beslutsunderlaget som loggpostens fält, ur ett beslut.

    Regelspelaren väger alternativen mot varandra och väljer det högsta. Då är
    ``best_value`` och det valda dragets värde samma sak, och skillnaden blir
    noll. Fältet som betyder något är i stället ``noise_cost``: hur mycket
    oförutsägbarheten (slumpen) flyttade väntevärdet bort från det renodlat
    bästa draget. Är ``best_action`` något annat än det valda draget kan det
    också bero på att reglerna inte tillät det bästa draget.
    """
    options = [
        dict(o) for o in (getattr(decision, "options", None) or []) if isinstance(o, dict)
    ]
    if not options:
        return {}
    fields: dict = {"options": options}
    belief = getattr(decision, "belief", None)
    if isinstance(belief, (int, float)):
        fields["belief"] = round(float(belief), 4)
    bases = [
        (o["action"], o["base"])
        for o in options
        if isinstance(o.get("base"), (int, float))
    ]
    if bases:
        best_action, best = max(bases, key=lambda pair: pair[1])
        fields["best_value"] = round(float(best), 4)
        fields["best_action"] = best_action
        chosen = next(
            (b for a, b in bases if a == getattr(decision, "action", None)), None
        )
        if chosen is not None:
            fields["noise_cost"] = round(float(best) - float(chosen), 4)
    return fields


def opponent_views(
    players: list,
    *,
    with_text: bool = False,
    with_evidence: bool = False,
) -> list[dict]:
    """Vad varje spelare tror om de andra, i den ordning spelarna står.

    En agent har en ``profiles``-mapp (motståndarnamn → profil). Den fylls vid
    matchslutet, när bedömaren bedömer motståndarna, och bärs sedan med in i nästa
    match. Alla bedömer, även den med vikten 0: hennes bild syns här men lämnas
    aldrig till henne själv.

    Bilder som saknar underlag (``source == "bordet"``) hoppas över: de
    säger inget om motståndaren och skulle bara skräpa i listan. ``with_text``
    lägger till profilens klartext, för vyerna i webbappen. Matchningsprotokollet
    sparar bara talen — texten går att räkna fram ur dem.

    ``with_evidence`` lägger till sekreterarens råa räkning per motståndare
    (antal synliga påståenden, avslöjanden, beslut). Utan den går det inte att
    skilja "bedömde fel" från "hade knappt sett något", vilket är hela poängen
    med att mäta bedömning i efterhand.
    """
    views: list[dict] = []
    for player in players:
        profiles = getattr(player, "profiles", None)
        shown = [
            (opp, prof)
            for opp, prof in (profiles or {}).items()
            if prof.source != "bordet"
        ]
        if not shown:
            continue
        tracker = getattr(player, "tracker", None)
        rows = []
        for opp, prof in shown:
            row = {"opponent": opp, "profile": prof.to_dict()}
            if with_text:
                row["text"] = prof.describe()
            if with_evidence and tracker is not None:
                row["evidence"] = tracker.evidence(opp)
            rows.append(row)
        views.append(
            {
                "agent": player.name,
                "role": player.role.key,
                "profiles": rows,
            }
        )
    return views


def _name_of_claim(value: int | None) -> str:
    return rules.name(value) if value is not None else "?"


#: De tre svaren som de skrivs i en motivering, i fast ordning så att
#: loggrader går att jämföra.
_SVARSORDNING = ("syna", "skicka", "slå")
_SVARSNAMN = {"syna": "synen", "skicka": "att skicka vidare", "slå": "slaget"}


def _tal(värde: float) -> str:
    """Talet som en svensk skriver det, utan enhet."""
    if round(värde, 2) == 0:
        return "0,00"
    return f"{värde:.2f}".replace(".", ",").replace("-", "−")


def svarsmotivering(entry: LogEntry) -> str:
    """Kort motivering till ett svar: vad alla tre alternativen var värda.

    Regelspelaren har inga egna ord, men den vägde tre tal mot varandra. Raden
    skriver ut alla tre i fast ordning och säger vilket som vägde tyngst.
    Avgjorde slumpen (``oförutsägbarhet``) sägs det rakt ut, för då är det valda
    talet inte det högsta; var det inte jämnt skrivs också hur mycket lättare
    det vägde. Slumpen heter slumpen också i loggen: ordet vi
    använde förut förklarade ingenting
    för den som läser loggen.
    """
    alternativ = [o for o in (entry.options or []) if o.get("action") in _SVARSNAMN]
    valt = next((o for o in alternativ if o["action"] == entry.action), None)
    if valt is None:
        return ""
    per = {o["action"]: o for o in alternativ}
    ordning = [a for a in _SVARSORDNING if a in per]
    if len(ordning) < 2:
        return ""

    lista = ", ".join(f"{a} {_tal(per[a]['base'])}" for a in ordning[:-1])
    lista += f" och {ordning[-1]} {_tal(per[ordning[-1]]['base'])} i spelvärde"

    valt_namn = _SVARSNAMN[entry.action]
    bästa = max((a for a in ordning if a != entry.action), key=lambda a: per[a]["base"])
    if valt["base"] >= per[bästa]["base"]:
        slut = f"{valt_namn.capitalize()} vägde tyngst."
    elif _tal(valt["base"]) == _tal(per[bästa]["base"]):
        slut = (
            f"{valt_namn.capitalize()} och {_SVARSNAMN[bästa]} vägde jämnt, "
            "och slumpen avgjorde."
        )
    else:
        # Skillnaden skrivs med samma avrundning som talen ovan, så raden inte
        # säger "jämnt" om ett gap som syns. Slumpmarginalen dras per svar, så det valda
        # svaret kan väga lättare än det bästa.
        skillnad = _tal(per[bästa]["base"] - valt["base"])
        slut = (
            f"{valt_namn.capitalize()} vägde {skillnad} lägre, "
            "men slumpen avgjorde."
        )
    return f"Motivering: {lista}. {slut}"


def _varv_not(entry: LogEntry) -> str:
    """Vad spelaren visste när bägaren kom tillbaka efter ett helt varv.

    Kunskapen är privat: bara den som satte påståendet vet om det var sant, och
    bara om den tittade. Raden säger därför vad spelaren hade att gå på, inte vad
    tärningarna visade — det står i ``truth``.
    """
    if entry.knew_false is True:
        return "Spelaren hade tittat och visste att påståendet var falskt."
    if entry.knew_false is False:
        return "Spelaren hade tittat och visste att påståendet var sant."
    return "Spelaren hade påstått utan att titta och visste inte vad tärningarna visade."


def _kunde_välja(entry: LogEntry) -> str:
    """Vilka svar som stod till buds, för en spelare som inte vägde tal.

    En LLM-spelare lämnar inga alternativvärden, men den som läser
    loggen ska ändå se att
    alla tre fanns med — och att slå inte går när påståendet är Meier.
    """
    if entry.options:
        return ""
    if entry.action == "slå":
        # Ett slag betyder att en höjning var möjlig, alltså fanns alla tre.
        return "Kunde välja: syna, skicka eller slå."
    if entry.claim is None or not rules.is_valid_value(entry.claim):
        return ""
    if rules.higher_options(entry.claim):
        return "Kunde välja: syna, skicka eller slå."
    return (
        "Kunde välja: syna eller skicka. "
        f"{_name_of_claim(entry.claim)} kan inte slås över."
    )


def describe_entry(entry: LogEntry) -> tuple[str, list[str]]:
    """Dela en loggpost i det öppna och det interna.

    ``public`` är raden en åskådare vid bordet skulle kunna skriva ned: vem som
    gjorde vad och vilket påstående som sades. ``internal`` är resten –
    tärningarna, om påståendet stämde, valet att titta eller inte, och modellens
    motivering. Ingen av delarna gissar: det som inte syns vid bordet hamnar i
    parentesen, och det som syns står på raden.
    """
    name = entry.player_name or "?"

    if entry.kind == "roll":
        verb = "slår om" if entry.reroll else "slår"
        return f"{name} {verb}", [
            f"Slog {rules.faces(*entry.dice)} {_name_of_claim(entry.shown)}"
        ]

    if entry.kind == "life":
        lost = entry.lives_lost or 1
        double = " (Meier kostar dubbelt)" if lost == 2 else ""
        return f"{name} förlorar {lost} liv{double} – {entry.lives_left} kvar", []

    if entry.kind == "lap":
        avstod = ", ".join(entry.declined) if entry.declined else "ingen"
        return "Meier går ett helt varv utan syn – omgången tar slut", [
            f"Ingen synade {_name_of_claim(entry.claim)}. {name} slår om och "
            "börjar en ny omgång.",
            f"Avstod: {avstod}.",
        ]

    if entry.kind == "game_over":
        return f"{entry.winner_name or name} vinner matchen", []

    if entry.kind == "abort":
        varv = entry.laps_in_a_row or MAX_MEIER_LAPS_IN_A_ROW
        avstod = ", ".join(entry.declined) if entry.declined else "ingen"
        return f"Matchen avbryts – {varv} Meier-omgångar i rad utan livsförlust", [
            f"Ingen synade {_name_of_claim(entry.claim)} på {varv} omgångar i rad, "
            "och inget liv stod på spel. Simulatorn stannar bordet i stället för "
            "att låta det snurra vidare.",
            f"Avstod: {avstod}.",
        ]

    claim = _name_of_claim(entry.claim)

    if entry.action == "syna":
        # Facit visas i synrutan som följer raden; varför spelaren synade hör hit.
        notes: list[str] = []
        if entry.lap_end:
            notes.append(
                "Bägaren hade gått ett helt varv, så det var spelarens eget "
                f"påstående. {_varv_not(entry)}"
            )
        motivering = svarsmotivering(entry)
        if motivering:
            notes.append(motivering)
        val = _kunde_välja(entry)
        if val:
            notes.append(val)
        return f"{name} synar {claim}", notes

    if entry.action == "skicka":
        verdict = "påståendet stämmer" if entry.truth else "påståendet är en bluff"
        notes = [
            f"Skickar vidare utan att titta. Tärningarna visar "
            f"{rules.faces(*entry.dice)} {_name_of_claim(entry.shown)} – {verdict}.",
        ]
        motivering = svarsmotivering(entry)
        if motivering:
            notes.append(motivering)
        val = _kunde_välja(entry)
        if val:
            notes.append(val)
        return f"{name} skickar vidare {claim}", notes

    # påstå, slå och höja: spelaren säger ett påstående.
    if entry.unseen:
        public = f"{name} påstår {claim} utan att titta på tärningarna"
    else:
        public = f"{name} tittar på tärningarna och påstår {claim}"

    notes: list[str] = []
    if entry.action == "slå":
        over = _name_of_claim(entry.accepted_claim or entry.previous_claim)
        notes.append(f"Var tvungen att påstå över {over}.")
        val = _kunde_välja(entry)
        if val:
            notes.append(val)
    elif entry.action == "höja":
        notes.append(
            "Bägaren hade gått ett helt varv, så påståendet måste höjas över "
            f"{_name_of_claim(entry.previous_claim)}. {_varv_not(entry)}"
        )

    if entry.unseen:
        # Utan titt vet spelaren inte vad tärningarna visar, men påståendet gäller
        # som alla andra: en syn avgör det, och då är det sant eller en bluff.
        notes.append(
            "Utan titt: påståendet stämmer med tärningarna."
            if entry.truth
            else "Utan titt: påståendet är en bluff."
        )
    else:
        notes.append("Påstår sant." if entry.truth else "Påstår bluff.")

    if entry.choice_line or entry.choice_reasoning:
        looked = "tittade inte" if entry.unseen else "tittade"
        reason = entry.choice_reasoning.strip()
        notes.append(f"Val: {looked}. {reason}" if reason else f"Val: {looked}.")

    if entry.corrected:
        notes.append(
            f"Modellen föreslog {_name_of_claim(entry.proposed)}; "
            f"påståendet rättades till {claim}."
        )

    if entry.reasoning:
        notes.append(f"Motivering: {entry.reasoning}")

    if entry.action == "slå":
        motivering = svarsmotivering(entry)
        if motivering:
            notes.append(motivering)

    return public, notes


@dataclass
class Session:
    """En pågående interaktiv Meier-session med flera agenter."""

    players: list[MeierPlayerAgent]
    order: list[int] = field(default_factory=list)
    round: int = 1
    lives: list[int] = field(default_factory=list)
    #: Antalet liv varje spelare började med. Kvittot skriver ut det.
    lives_start: int = 3
    log: list[LogEntry] = field(default_factory=list)
    rng: random.Random = field(default_factory=random.Random)
    finished: bool = False
    result: CallResult | None = None
    #: Sant när simulatorn avbröt matchen i stället för att en syn avgjorde den.
    aborted: bool = False
    #: Meier-omgångar i rad utan att något liv förlorats. Nollställs vid varje
    #: livsförlust, och avbryter matchen vid ``MAX_MEIER_LAPS_IN_A_ROW``.
    meier_laps_in_a_row: int = 0

    #: Visste den som satte det stående påståendet vad tärningarna visade? Sant
    #: när spelaren tittade, falskt när påståendet lades utan att titta. Bara den
    #: som satte påståendet får veta det, och bara vid ett helt varv.
    claimer_knows: bool = True
    #: Hur påståendet som väntar på svar restes, så som bordet ser det. Bara
    #: öppningen ändrar bilden i bastaktiken (se ``policy.OPENING``); de övriga
    #: sparas för bedömningen.
    claim_situation: str = ""
    #: Påståendet som det stående påståendet höjdes över, alltså klivet bakåt.
    #: ``None`` vid en öppning. Alla påståenden är offentliga, så den som svarar
    #: får veta klivet (se ``policy.BasePolicy.belief``).
    previous_claim: int | None = None
    #: Valfri motståndarmodell. Motorn matar den med varje händelse i takt med
    #: att den blir offentlig, så en läsande agent bara ser det en riktig spelare
    #: skulle se. ``None`` = ingen spårning.
    tracker: OpponentTracker | None = None

    # -- Steg som väntar på bekräftelse ------------------------------------
    step_kind: str = ""  # "roll", "action" eller "lap_end"
    pending_dice: tuple[int, int] | None = None  # det hemliga slaget (tärningar)
    pending_claim: int | None = None  # aktuellt påstående
    claimer: int = 0  # spelarindex för den som satte påståendet
    holder: int = 0  # spelarindex för den som ansvarar för påståendet (kan ha skickat vidare)
    actor: int = 0  # spelarindex som ska agera
    #: Spelarindex för den som senast *annonserade* ett påstående (påstående/höja/slå). Det är
    #: den spelaren ett avslöjande attribueras till.
    last_announcer: int = 0
    #: Hur det stående påståendet kom till, ett av ``CLAIM_KINDS``. Följer med
    #: påståendet även när det skickas vidare, så facit hamnar rätt.
    claim_kind: str = "looked"
    #: Namnen på dem som skickade vidare det påstående som står. Nollställs när
    #: ett nytt påstående sätts. Vid ett Meier-varv är listan svaret på vilka
    #: som avstod från att syna.
    passed: list[str] = field(default_factory=list)

    @classmethod
    def new(
        cls,
        players: list[MeierPlayerAgent],
        *,
        lives: int = 3,
    ) -> "Session":
        if len(players) < 2:
            raise ValueError("En Meier-session kräver minst två spelare")
        session = cls(
            players=players,
            order=list(range(len(players))),
            lives=[lives] * len(players),
            lives_start=lives,
        )
        # Agenterna får bordets läge genom en källa i stället för en kopia: vyn
        # byggs när beslutet ska fattas, så den är alltid färsk.
        for player in session.players:
            player.table_source = session.table_view
        # Slumpen avgör ordningen på spelarna (och därmed vem som börjar).
        session.rng.shuffle(session.order)
        session._prepare_round(starter=session.order[0])
        return session

    # -- Hjälpare -----------------------------------------------------------
    @property
    def current_player(self) -> MeierPlayerAgent:
        return self.players[self.actor]

    def name_of(self, idx: int) -> str:
        return self.players[idx].name

    def _prepare_round(self, *, starter: int) -> None:
        """Starta en ny omgång: den som börjar slår och tittar i smyg.

        Tärningsutfallet loggas direkt som en egen rad (indata). Påståendet läggs
        sedan på som en egen rad när spelaren har svarat.
        """
        self.pending_dice = rules.roll(self.rng)
        self.step_kind = "roll"
        self.actor = starter
        self.claimer = starter
        self.holder = starter
        self.pending_claim = None
        self.previous_claim = None
        self.passed = []
        self._log_roll(
            player=self.players[starter].name,
            dice=self.pending_dice,
            shown=rules.read_dice(*self.pending_dice),
        )

    def _log_roll(
        self, *, player: str, dice: tuple[int, int], shown: int, reroll: bool = False
    ) -> LogEntry:
        """Logga ett tärningsutfall som en egen rad (indata till spelaren).

        ``action`` sätts till ``"slag"`` med flit. Standardvärdet är ``"påstå"``,
        och då räknades rena tärningsrader som påståenden i analysen.
        """
        entry = LogEntry(
            kind="roll",
            round=self.round,
            dice=dice,
            shown=shown,
            action="slag",
            player_name=player,
            reroll=reroll,
        )
        return self._append(entry)

    def _prepare_action(self, *, actor: int) -> None:
        """Nästa spelare ska agera mot ett påstående (slå/syna/skicka)."""
        self.actor = actor
        self.step_kind = "action"

    def _prepare_lap_end(self) -> None:
        """Bägaren är tillbaka hos den som satte påståendet: syna eller höja."""
        self.actor = self.claimer
        self.step_kind = "lap_end"

    def _next_actor(self, idx: int) -> int:
        """Nästa spelare i sittordning som fortfarande är med."""
        pos = self.order.index(idx)
        n = len(self.order)
        for step in range(1, n + 1):
            cand = self.order[(pos + step) % n]
            if self.lives[cand] > 0:
                return cand
        return idx

    def _previous_active(self, idx: int) -> int:
        """Närmaste spelare före ``idx`` i sittordning som fortfarande är med."""
        pos = self.order.index(idx)
        n = len(self.order)
        for step in range(1, n + 1):
            cand = self.order[(pos - step) % n]
            if self.lives[cand] > 0:
                return cand
        return idx

    def _active_indices(self) -> list[int]:
        return [i for i in self.order if self.lives[i] > 0]

    def _svar_kvar(self) -> int:
        """Hur många som kan svara innan bägaren går tillbaka till den som sade.

        Räknat från den som svarar nu och framåt, den som satte påståendet
        inräknad. 1 betyder att ett pass fullbordar varvet: den som svarar sitter
        sist före den som vet.
        """
        if self.claimer is None:
            return 0
        n = 0
        idx = self.actor
        for _ in range(len(self.order)):
            idx = self._next_actor(idx)
            n += 1
            if idx == self.claimer:
                break
        return n

    # -- Motståndarmodell: mata spåraren när något blir offentligt ----------
    def _notify_claim(self, player_name: str, *, kind: str) -> None:
        if self.tracker is not None:
            self.tracker.observe_claim(player_name, kind=kind)

    def _notify_decision(
        self, player_name: str, action: str, *, claim: int, holder: str
    ) -> None:
        """Ett svar är offentligt: både vad som sades och vem som bar det."""
        if self.tracker is not None:
            self.tracker.observe_decision(
                player_name, action, claim=claim, holder=holder
            )

    def _notify_reveal(
        self, bearer_idx: int, *, kind: str, was_bluff: bool, claim: int
    ) -> None:
        """Facit efter en syn, attribuerat till den som bar påståendet."""
        if self.tracker is not None:
            self.tracker.reveal(
                self.name_of(bearer_idx), was_bluff=was_bluff, kind=kind, claim=claim
            )

    def kliv_of(self, claim: int) -> int | None:
        """Hur många steg över det förra påståendet ``claim`` ligger.

        ``None`` vid en öppning: där finns inget kliv att bedöma.
        """
        if self.previous_claim is None:
            return None
        return rules.rank(self.previous_claim) - rules.rank(claim)

    def _ask_decide(self, player, claim: int):
        """Fråga spelaren om ett påstående och skicka med vem som håller det.

        Den som överväger att syna får veta *vem* den möter, så en läsande agent
        kan använda motståndarens profil. Icke-läsande agenter ignorerar det.

        Spelaren får också sin plats: hur många som kan svara innan bägaren går
        tillbaka till den som satte påståendet, och om den spelaren tittade. Båda
        är offentliga — passkedjan syns, och bägaren lyfts synligt.
        """
        return player.decide(
            claim,
            lives=self.lives[self.actor],
            opponent=self.name_of(self.holder),
            situation=self.claim_situation,
            kliv=self.kliv_of(claim),
            svar_kvar=self._svar_kvar(),
            tittade=self.claimer_knows,
        )

    # -- Vad bordet ser ----------------------------------------------------
    def table_view(self, *, rounds: int = 3) -> TableView:
        """Läget vid bordet: liv, vilka som skickat vidare och de senaste omgångarna.

        Bara offentlig information. Den som fattar beslut får samma bild som en
        spelare vid bordet hade haft — inte tärningarna under locket och inte
        motståndarnas inställningar.
        """
        return TableView(
            round=self.round,
            lives=tuple(
                (self.name_of(i), self.lives[i]) for i in range(len(self.players))
            ),
            events=self._round_summaries(rounds),
            passed=tuple(self.passed),
        )

    def _round_summaries(self, limit: int) -> tuple[TableEvent, ...]:
        """De senaste färdigspelade omgångarna som korta meningar."""
        klara = sorted({e.round for e in self.log if e.round < self.round})
        rader: list[TableEvent] = []
        for omgång in klara[-limit:]:
            text = self._round_text(omgång, [e for e in self.log if e.round == omgång])
            if text:
                rader.append(TableEvent(round=omgång, text=text))
        return tuple(rader)

    def _round_text(self, omgång: int, rader: list[LogEntry]) -> str:
        """En omgång i publika ord: vad som sades, vem som synade, vad tärningarna visade.

        Långa varv kedjar ihop sig (höjning, två som skickar vidare, höjning …).
        De sammanhängande vidarebefordringarna slås ihop, och en omgång som ändå
        blir för lång kortas i mitten — början och slutet bär informationen.
        """
        delar: list[str] = []
        synad: int | None = None
        vidare: list[str] = []

        def spara_vidare() -> None:
            if not vidare:
                return
            if len(vidare) == 1:
                delar.append(f"{vidare[0]} skickade vidare")
            else:
                delar.append(
                    f"{len(vidare)} skickade vidare ({', '.join(vidare)})"
                )
            vidare.clear()

        for rad in rader:
            if rad.kind == "action":
                if rad.action == "skicka":
                    vidare.append(rad.player_name or "")
                    continue
                spara_vidare()
                namn = rad.player_name or ""
                if rad.action == "påstå":
                    hur = "öppnade med" if rad.situation == OPENING else "sa"
                    delar.append(f"{namn} {hur} {rules.name(rad.claim)}")
                elif rad.action == "höja":
                    delar.append(f"{namn} måste höja och sa {rules.name(rad.claim)}")
                elif rad.action == "slå":
                    hur = "utan att titta" if rad.unseen else "efter att ha tittat"
                    delar.append(f"{namn} slog {hur} och sa {rules.name(rad.claim)}")
                elif rad.action == "syna":
                    synad = rad.accepted_claim
                    delar.append(f"{namn} synade {rules.name(rad.accepted_claim)}")
            elif rad.kind == "life":
                spara_vidare()
                if synad is not None:
                    sant = rules.is_true_claim(synad, rad.shown)
                    delar.append(
                        f"tärningarna visade {rules.name(rad.shown)}, så påståendet "
                        f"var {'sant' if sant else 'en bluff'}"
                    )
                delar.append(
                    f"{rad.player_name} förlorade {rad.lives_lost} liv "
                    f"och har {rad.lives_left} kvar"
                )
            elif rad.kind == "lap":
                spara_vidare()
                delar.append("ingen synade, så ingen livsförlust")
        spara_vidare()
        if not delar:
            return ""
        if len(delar) > 7:
            delar = delar[:3] + ["…"] + delar[-3:]
        mening = "; ".join(delar)
        return f"Omgång {omgång}: {mening}."

    def _log_game_over(self) -> LogEntry | None:
        """Logga en egen rad när matchen är slut och en vinnare står kvar."""
        alive = self._active_indices()
        if len(alive) != 1:
            return None
        winner_idx = alive[0]
        entry = LogEntry(
            kind="game_over",
            round=self.round,
            dice=self.pending_dice or (1, 1),
            shown=rules.read_dice(*(self.pending_dice or (1, 1))),
            action="slut",
            player=self.players[winner_idx].role.key,
            player_name=self.name_of(winner_idx),
            winner_name=self.name_of(winner_idx),
            winner_role=self.players[winner_idx].role.key,
            active_players=1,
        )
        return self._append(entry)

    def _log_abort(self) -> LogEntry:
        """Stäng matchen när för många Meier-omgångar gått utan livsförlust.

        Ingen vinner: matchen avgjordes inte, den tog slut. Raden finns för att
        avbrottet ska synas i loggen och gå att räkna i serierna, så att det går
        att se om regeln någonsin slår till i verklig speltaktik.
        """
        self.aborted = True
        dice = self.pending_dice or (1, 1)
        return self._append(
            LogEntry(
                kind="abort",
                round=self.round,
                dice=dice,
                shown=rules.read_dice(*dice),
                action="avbruten",
                player=self.players[self.claimer].role.key,
                player_name=self.name_of(self.claimer),
                claim=self.pending_claim,
                passes=len(self.passed),
                declined=list(self.passed),
                active_players=len(self._active_indices()),
                laps_in_a_row=self.meier_laps_in_a_row,
            )
        )

    def _finish(self) -> None:
        self.finished = True
        self.step_kind = ""
        self._log_game_over()
        self.pending_dice = None
        self.pending_claim = None
        self._assess_opponents()

    def _assess_opponents(self) -> None:
        """Låt varje spelare bedöma motståndarna. En gång, när matchen är slut.

        Under matchen spelar var och en på den bild hon hade med sig in — om hon
        använder den — för en människa kan inte bedöma en motståndare efter ett
        påstående, knappt efter en omgång. Det är först nu underlaget för en ny
        bild finns.
        """
        names = [self.name_of(i) for i in self.order]
        for idx in self.order:
            assess = getattr(self.players[idx], "assess_opponents", None)
            if assess is not None:
                assess(names)

    # -- Grinden: bekräfta och utför nästa steg ----------------------------
    def advance(self) -> LogEntry | None:
        """Bekräfta (OK) det aktuella steget och utför det.

        Returnerar loggposten om steget var ett svar, annars None.
        """
        if self.finished:
            raise ValueError("Sessionen är redan avslutad")
        if self.step_kind == "":
            raise ValueError("Inget steg väntar på bekräftelse")

        if self.step_kind == "roll":
            return self._resolve_roll()
        if self.step_kind == "lap_end":
            return self._resolve_lap_end()
        return self._resolve_action()

    def run_to_call(self, *, max_steps: int = 200) -> list[LogEntry]:
        """Kör hela flödet fram till en syn (eller tills spelet tar slut).

        Returnerar de loggposter som skapades. Ett skyddsnät stoppar efter
        ``max_steps`` steg om ingen vill syna.
        """
        created: list[LogEntry] = []
        steps = 0
        while not self.finished and self.step_kind and self.result is None:
            steps += 1
            if steps > max_steps:
                break
            entry = self.advance()
            if entry is not None:
                created.append(entry)
        return created

    def play_to_end(
        self,
        *,
        max_steps: int = 20000,
        on_round: "callable[[int, int], None] | None" = None,
    ) -> LogEntry | None:
        """Spela hela sessionen klart, omgång för omgång, utan grind.

        Används för batchkörning av många matcher. Returnerar den sista
        loggposten. Ett skyddsnät stoppar efter ``max_steps`` steg.

        ``on_round(omgång, kvar)`` anropas när en ny omgång tar vid, så att en
        pågående match kan visas levande i stället för att se ut att ha fastnat.
        """
        last: LogEntry | None = None
        steps = 0
        round_no = self.round
        while not self.finished and self.step_kind and steps < max_steps:
            steps += 1
            last = self.advance()
            if on_round is not None and self.round != round_no:
                round_no = self.round
                on_round(round_no, len(self._active_indices()))
        return last

    def run_to_end(self, *, max_steps: int = 20000) -> list[LogEntry]:
        """Spela hela matchen klart och returnera alla nya loggposter.

        Samma flöde som ``play_to_end``, men avsett för den interaktiva
        sessionen: grindens steg bekräftas automatiskt tills någon står kvar
        som vinnare. Ett skyddsnät stoppar efter ``max_steps`` steg.
        """
        created: list[LogEntry] = []
        steps = 0
        while not self.finished and self.step_kind and steps < max_steps:
            steps += 1
            entry = self.advance()
            if entry is not None:
                created.append(entry)
        return created

    def run_to_round_end(self, *, max_steps: int = 200) -> list[LogEntry]:
        """Kör flödet fram till omgångens slut.

        En omgång tar slut när någon synar (någon förlorar ett liv) eller när
        påståendet Meier går ett helt varv tillbaka och den som påstod slår om. Båda
        fallen startar en ny omgång, så vi kör tills omgångsnumret ändras – eller
        tills spelet tar slut.
        """
        created: list[LogEntry] = []
        start_round = self.round
        steps = 0
        while not self.finished and self.step_kind and steps < max_steps:
            steps += 1
            entry = self.advance()
            if entry is not None:
                created.append(entry)
            if self.round != start_round:
                break
        return created

    # -- Steg 1: tärningsslaget (första påståendet) -----------------------------
    def _resolve_roll(self) -> LogEntry:
        dice = self.pending_dice
        assert dice is not None
        player = self.players[self.actor]
        # Den som sitter näst efter är den som först får svara på påståendet.
        ann = player.announce(dice, opponent=self.name_of(self._next_actor(self.actor)))
        self._notify_claim(player.name, kind="looked")
        entry = self._log_entry(
            player, dice, ann, action="påstå", previous_claim=None, unseen=False, actor_idx=self.actor
        )
        self.pending_claim = ann.claim
        self.previous_claim = None
        self.claimer = self.actor
        self.holder = self.actor
        self.last_announcer = self.actor
        self.claim_kind = "looked"
        self.claimer_knows = True
        self.passed = []
        self._prepare_action(actor=self._next_actor(self.actor))
        return entry

    # -- Steg 2: slå, syna eller skicka vidare -----------------------------
    def _resolve_action(self) -> LogEntry | None:
        claim = self.pending_claim
        assert claim is not None
        player = self.players[self.actor]
        decision = self._ask_decide(player, claim)

        if decision.action == "syna":
            self._notify_decision(
                player.name, "syna", claim=claim, holder=self.name_of(self.holder)
            )
            return self._resolve_call(player, decision)

        if decision.action == "slå":
            self._notify_decision(
                player.name, "slå", claim=claim, holder=self.name_of(self.holder)
            )
            # Spelaren skakar bägaren på nytt. Reglerna låter spelaren lyfta på
            # locket på sitt eget slag; att avstå är ett eget val (fintaktik).
            dice = rules.roll(self.rng)
            self._log_roll(
                player=player.name, dice=dice, shown=rules.read_dice(*dice), reroll=True
            )
            ann = player.announce_shake(
                dice, previous_claim=claim, opponent=self.name_of(self._next_actor(self.actor))
            )
            ann = self._enforce_claim(ann, previous_claim=claim)
            self._notify_claim(player.name, kind="unlooked" if ann.unseen else "looked")
            entry = self._log_entry(
                player,
                dice,
                ann,
                action="slå",
                previous_claim=claim,
                unseen=ann.unseen,
                accepted_claim=claim,
                actor_idx=self.actor,
                choice_line=ann.choice_line,
                choice_reasoning=ann.choice_reasoning,
                decision=decision,
            )
            self.pending_dice = dice
            self.pending_claim = ann.claim
            self.previous_claim = claim
            self.claimer = self.actor
            self.holder = self.actor
            self.last_announcer = self.actor
            self.claim_kind = "unlooked" if ann.unseen else "looked"
            self.claimer_knows = not ann.unseen
            self.passed = []
            self._after_claim(actor=self.actor)
            return entry

        # Skicka vidare: samma påstående går vidare. Spelaren tar över ansvaret för påståendet.
        self._notify_decision(
            player.name, "skicka", claim=claim, holder=self.name_of(self.holder)
        )
        # Att skicka vidare är också ett påstående: spelaren tar över ansvaret
        # för det utan att ha tittat.
        self._notify_claim(player.name, kind="sent_on")
        entry = LogEntry(
            kind="action",
            round=self.round,
            dice=self.pending_dice or (1, 1),
            shown=rules.read_dice(*(self.pending_dice or (1, 1))),
            player=player.role.key,
            player_name=player.name,
            claim=claim,
            # Spelaren sa inget eget bud, men bär nu budet. Flaggan beskriver
            # därför budet mot tärningarna – inte spelaren – och ska inte sättas
            # till False rakt av, då ser varje vidarebefordran ut som en bluff.
            truth=rules.is_true_claim(
                claim, rules.read_dice(*(self.pending_dice or (1, 1)))
            ),
            line=decision.line,
            reasoning=decision.reasoning,
            action="skicka",
            previous_claim=claim,
            accepted_claim=claim,
            actor_lives=self.lives[self.actor],
            active_players=len(self._active_indices()),
            situation=self.claim_situation,
            **decision_fields(decision),
        )
        self._append(entry)
        self.holder = self.actor
        self.claim_kind = "sent_on"
        self.passed.append(player.name)
        self._after_claim(actor=self.actor)
        return entry

    # -- Steg 3: fullt varv utan syn när bägaren gått ett helt varv ------------
    def _resolve_raise(self, *, knew_false: bool | None = None) -> LogEntry:
        claim = self.pending_claim
        assert claim is not None
        player = self.players[self.claimer]
        # Tärningarna slås om när bägaren gått ett helt varv. Den som bär
        # påståendet väljer själv om den tittar på dem eller påstår utan att
        # titta (som vid ett slag).
        dice = rules.roll(self.rng)
        self._log_roll(
            player=player.name, dice=dice, shown=rules.read_dice(*dice), reroll=True
        )
        ann = player.announce_full_lap(
            dice, previous_claim=claim, opponent=self.name_of(self._next_actor(self.claimer))
        )
        ann = self._enforce_claim(ann, previous_claim=claim)
        # Full omgång utan syn: höjningen är påtvingad, så den räknas som egen sort.
        self._notify_claim(player.name, kind="full_lap")
        entry = self._log_entry(
            player,
            dice,
            ann,
            action="höja",
            previous_claim=claim,
            unseen=ann.unseen,
            actor_idx=self.claimer,
            choice_line=ann.choice_line,
            choice_reasoning=ann.choice_reasoning,
            lap_end=True,
            knew_false=knew_false,
        )
        self.pending_dice = dice
        self.pending_claim = ann.claim
        self.previous_claim = claim
        self.holder = self.claimer
        self.last_announcer = self.claimer
        self.claim_kind = "full_lap"
        self.claimer_knows = not ann.unseen
        self.passed = []
        self._after_claim(actor=self.claimer)
        return entry

    def _enforce_claim(self, ann, *, previous_claim: int):
        """Se till att ett påstående som står kvar är strikt högre än det förra.

        Spelaragenten korrigerar redan ett olagligt påstående (se
        ``MeierPlayerAgent._coerce_claim``), men påståendet som *står* får aldrig vara
        lägre än det förra. Minsta lagliga höjning tar över i så fall, och
        ``corrected`` markeras så att loggen visar att påståendet rättades.
        Sant eller falskt avgörs mot tärningarna som för alla andra påståenden:
        den minsta lagliga höjningen kan stå sig, och då är den ingen bluff.
        """
        if rules.is_valid_value(ann.claim) and rules.is_higher(ann.claim, previous_claim):
            return ann
        higher = rules.higher_options(previous_claim)
        if not higher:
            # Ingen höjning finns (påståendet är Meier) – kan inte korrigeras här.
            return ann
        claim = higher[-1]
        return replace(
            ann,
            claim=claim,
            truth=rules.is_true_claim(claim, ann.shown),
            corrected=True,
        )

    def _after_claim(self, *, actor: int) -> None:
        """Efter ett påstående: gå vidare till nästa spelare – eller hela varvet runt."""
        nxt = self._next_actor(actor)
        if nxt == self.claimer:
            # Bägaren är tillbaka hos den som satte påståendet. Den får inte skicka
            # vidare, så den väljer mellan att syna och att höja. Vid Meier finns
            # inget högre, och då är höjningen ett omslag som börjar en ny omgång.
            self._prepare_lap_end()
        else:
            self._prepare_action(actor=nxt)

    def _log_lap(self) -> LogEntry:
        """Stäng omgången när ett Meier-påstående gått ett helt varv utan syn.

        Ingen spelare agerar: raden bokför att bordet avstod, vilka som avstod
        och vem som nu slår om. Inga liv förloras, men påståendet försvinner
        med omslaget.
        """
        claim = self.pending_claim
        dice = self.pending_dice or (1, 1)
        player = self.players[self.claimer]
        entry = LogEntry(
            kind="lap",
            round=self.round,
            dice=dice,
            shown=rules.read_dice(*dice),
            action="varv",
            player=player.role.key,
            player_name=player.name,
            claim=claim,
            passes=len(self.passed),
            declined=list(self.passed),
            actor_lives=self.lives[self.claimer],
            active_players=len(self._active_indices()),
        )
        return self._append(entry)

    # -- Steg 3b: bägaren tillbaka efter ett helt varv (syna eller höja) -------
    def _resolve_lap_end(self) -> LogEntry | None:
        """Bägaren har gått ett helt varv tillbaka: syna eller höja?

        Den som satte påståendet vet själv om det var sant, utom när det lades
        utan att titta. Kunskapen är privat: ingen annan får veta vad bägaren
        visade förrän någon synar. Motorn skickar den därför bara till den som
        satte påståendet, aldrig till bordet.

        Synar spelaren fälls påståendet som vilken syn som helst, och det är den
        som skickade vidare sist som betalar. Höjer spelaren går flödet vidare som
        förut; vid Meier är höjningen ett omslag som börjar en ny omgång.
        """
        claim = self.pending_claim
        assert claim is not None
        player = self.players[self.claimer]
        dice = self.pending_dice or (1, 1)
        shown = rules.read_dice(*dice)
        knows_false = (
            None if not self.claimer_knows else rules.compare(claim, shown) > 0
        )
        decision = player.choose_at_lap_end(
            claim,
            lives=self.lives[self.claimer],
            knows_false=knows_false,
            opponent=self.name_of(self._next_actor(self.claimer)),
        )

        if decision.action == "syna":
            self.actor = self.claimer
            self._notify_decision(
                player.name, "syna", claim=claim, holder=self.name_of(self.holder)
            )
            return self._resolve_call(
                player, decision, at_lap_end=True, knew_false=knows_false
            )

        if not rules.is_meier(claim):
            return self._resolve_raise(knew_false=knows_false)

        lap = self._log_lap()
        self.meier_laps_in_a_row += 1
        if self.meier_laps_in_a_row >= MAX_MEIER_LAPS_IN_A_ROW:
            self._log_abort()
            self._finish()
            return lap
        self.round += 1
        self._prepare_round(starter=self.claimer)
        return lap

    # -- Steg 4: synen -----------------------------------------------------
    def _resolve_call(
        self,
        caller_agent: MeierPlayerAgent,
        decision=None,
        *,
        at_lap_end: bool = False,
        knew_false: bool | None = None,
    ) -> LogEntry:
        claim = self.pending_claim
        dice = self.pending_dice
        assert claim is not None and dice is not None
        shown = rules.read_dice(*dice)
        caller_idx = self.actor
        # Den som ansvarar för påståendet: den som sa det senast (eller skickade
        # vidare och därmed tog över ansvaret). Det är den "föregående spelaren"
        # i regeln, inte nödvändigtvis den som först satte påståendet.
        holder_idx = self.holder

        result = rules.resolve_call(claim, shown)
        loser_idx = caller_idx if result.caller_loses else holder_idx
        self.lives[loser_idx] = max(0, self.lives[loser_idx] - result.lives)
        # Ett liv förlorat bryter sviten: nästa Meier-varv är det första i en ny.
        self.meier_laps_in_a_row = 0

        entry = LogEntry(
            kind="action",
            round=self.round,
            dice=dice,
            shown=shown,
            player=caller_agent.role.key,
            player_name=caller_agent.name,
            claim=claim,
            truth=False,
            line=getattr(decision, "line", "") or "",
            reasoning=getattr(decision, "reasoning", "") or "",
            action="syna",
            previous_claim=claim,
            accepted_claim=claim,
            actor_lives=self.lives[caller_idx],
            active_players=len(self._active_indices()),
            caller_loses=result.caller_loses,
            holder_name=self.name_of(holder_idx),
            situation=self.claim_situation,
            lap_end=at_lap_end,
            knew_false=knew_false if at_lap_end else None,
            **decision_fields(decision),
        )
        self._append(entry)

        # En egen rad om det förlorade livet, direkt efter synen.
        self._log_life(loser_idx, result.lives, active_players=len(self._active_indices()))

        self.result = CallResult(
            claim=claim,
            shown=shown,
            caller=self.name_of(caller_idx),
            claimer=self.name_of(self.claimer),
            holder=self.name_of(holder_idx),
            caller_loses=result.caller_loses,
            loser=self.name_of(loser_idx),
            lives=result.lives,
            reasoning=getattr(decision, "reasoning", "") or "",
            line=getattr(decision, "line", "") or "",
        )

        # Facit är nu offentligt — tärningarna ligger på bordet. Först nu får
        # motståndarmodellen veta om påståendet var en bluff. Det gäller också
        # den som påstod utan att titta: synen dömer påståendet lika hårt, och
        # facit bokförs som "unlooked" (se ``_notify_reveal``).
        self._notify_reveal(
            self.holder,
            kind=self.claim_kind,
            was_bluff=not rules.is_true_claim(claim, shown),
            claim=claim,
        )
        if self.tracker is not None:
            self.tracker.record_call_outcome(
                self.name_of(caller_idx), won=not result.caller_loses
            )

        if len(self._active_indices()) <= 1:
            self._finish()
            return entry

        # Nästa omgång: bägaren går till föregående spelare (före den som förlorade
        # livet), som slår och börjar en ny omgång.
        self.round += 1
        self._prepare_round(starter=self._previous_active(loser_idx))
        return entry

    def _log_life(self, loser_idx: int, lost: int, *, active_players: int | None = None) -> LogEntry:
        """Logga en egen rad när någon förlorar ett (eller två) liv."""
        entry = LogEntry(
            kind="life",
            round=self.round,
            dice=self.pending_dice or (1, 1),
            shown=rules.read_dice(*(self.pending_dice or (1, 1))),
            action="liv",
            player=self.players[loser_idx].role.key,
            player_name=self.name_of(loser_idx),
            lives_lost=lost,
            lives_left=self.lives[loser_idx],
            active_players=active_players,
            standings=self._standings(),
        )
        return self._append(entry)

    # -- Hjälpare för loggposter -------------------------------------------
    def _append(self, entry: LogEntry) -> LogEntry:
        """Lägg raden i loggen med sin öppna och sin interna del ifylld."""
        entry.public, entry.internal = describe_entry(entry)
        self.log.append(entry)
        return entry

    def _log_entry(
        self,
        player: MeierPlayerAgent,
        dice: tuple[int, int],
        ann,
        *,
        action: str,
        previous_claim: int | None,
        unseen: bool,
        accepted_claim: int | None = None,
        actor_idx: int | None = None,
        choice_line: str = "",
        choice_reasoning: str = "",
        decision=None,
        lap_end: bool = False,
        knew_false: bool | None = None,
    ) -> LogEntry:
        # Hur påståendet restes följer av draget, och gäller både raden och de
        # svar som kommer efter den.
        self.claim_situation = {
            "påstå": OPENING,
            "slå": "otittad" if unseen else "tittad",
            "höja": "tvingad",
        }.get(action, "")
        entry = LogEntry(
            kind="action",
            round=self.round,
            player=player.role.key,
            player_name=player.name,
            dice=dice,
            shown=ann.shown,
            claim=ann.claim,
            truth=ann.truth,
            line=ann.line,
            reasoning=ann.reasoning,
            action=action,
            previous_claim=previous_claim,
            accepted_claim=accepted_claim,
            proposed=ann.proposed,
            corrected=ann.corrected,
            unseen=unseen,
            choice_line=choice_line,
            choice_reasoning=choice_reasoning,
            actor_lives=self.lives[actor_idx] if actor_idx is not None else None,
            active_players=len(self._active_indices()),
            situation=self.claim_situation,
            lap_end=lap_end,
            knew_false=knew_false,
            **decision_fields(decision),
        )
        return self._append(entry)

    def stop(self) -> None:
        self.finished = True
        self.step_kind = ""
        self.pending_dice = None
        self.pending_claim = None

    def _standings(self) -> list[dict]:
        """Livsställning per spelare i spelordning (för sammanställningen)."""
        return [
            {
                "name": self.players[i].name,
                "role": self.players[i].role.key,
                "lives": self.lives[i],
                "active": self.lives[i] > 0,
            }
            for i in self.order
        ]

    def _winner(self) -> dict | None:
        """Vinnaren när matchen är slut (en spelare kvar), annars None."""
        alive = self._active_indices()
        if len(alive) != 1:
            return None
        idx = alive[0]
        return {"name": self.name_of(idx), "role": self.players[idx].role.key}

    # -- Serialisering ------------------------------------------------------
    def to_dict(self) -> dict:
        pending = None
        if self.step_kind:
            pending = {"kind": self.step_kind}
            # Tärningarna är alltid med – de är indata till spelaren i omgången.
            if self.pending_dice is not None:
                shown = rules.read_dice(*self.pending_dice)
                pending["dice"] = list(self.pending_dice)
                pending["shown"] = shown
                pending["shown_name"] = rules.name(shown)
            if self.pending_claim is not None:
                pending["claim"] = self.pending_claim
                pending["claim_name"] = rules.name(self.pending_claim)
                pending["claimer"] = self.name_of(self.claimer)
                pending["holder"] = self.name_of(self.holder)

        return {
            "phase": self._phase(),
            "aborted": self.aborted,
            "round": self.round,
            "order": [
                {
                    "name": self.players[i].name,
                    "role": self.players[i].role.key,
                    "index": i,
                    "lives": self.lives[i],
                }
                for i in self.order
            ],
            "starter": self.name_of(self.order[0]),
            "current": {
                "name": self.current_player.name,
                "role": self.current_player.role.key,
            }
            if self.step_kind
            else None,
            "step_kind": self.step_kind,
            "pending": pending,
            "result": self.result.to_dict() if self.result else None,
            "standings": self._standings(),
            "winner": self._winner(),
            "views": self._views(),
            "assessment": self._assessment() if self.finished else None,
            "log": [e.to_dict() for e in self.log],
        }

    def _views(self) -> list[dict]:
        """Vad varje agent tror om de andra, för insyn i webbappen.

        Under matchen är det bilden från förra matchslutet. Läsarna fyller på
        sin ``profiles`` när de möter en motståndare, så vyn hämtar den sparade
        bilden först — annars skulle rutan bara visa de motståndare spelaren
        råkade möta innan matchen tog slut.
        """
        players = [self.players[i] for i in self.order]
        for player in players:
            refresh = getattr(player, "refresh_profiles", None)
            if refresh is not None:
                refresh()
        return opponent_views(players, with_text=True)

    def _assessment(self) -> list[dict]:
        """Spelarnas bild av varandra när matchen är slut.

        Varje spelare får en rad, också den som inte läser motståndare: då står
        det att bilden saknas och varför. Att hoppa över raden skulle se ut som
        att spelaren glömts bort, inte som att den spelar utan bedömning.
        """
        views = {v["agent"]: v for v in self._views()}
        rows: list[dict] = []
        for idx in self.order:
            player = self.players[idx]
            view = views.get(player.name)
            profiling = getattr(getattr(player, "params", None), "opponent_profiling", 0.0) or 0.0
            if view is not None:
                note = ""
            elif profiling <= 0.0:
                note = "Bedömer, men använder inte bilden – spelar på grundtaktiken."
            else:
                note = "Har inte hunnit se tillräckligt för att bilda sig en uppfattning."
            rows.append(
                {
                    "agent": player.name,
                    "role": player.role.key,
                    # Alla bedömer nu. Flaggan säger om spelaren också
                    # använder bilden när hon väljer drag.
                    "reads": profiling > 0.0,
                    "profiles": view["profiles"] if view else [],
                    "note": note,
                }
            )
        return rows

    def _phase(self) -> str:
        if self.finished:
            return "finished"
        return "awaiting_ok"
