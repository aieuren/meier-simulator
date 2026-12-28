"""Spelarregistret: spelarna som möts i matcherna.

En **spelare** är ett namn, en beskrivning, en **profil** och en **speltaktik**.
De tre slagen ligger i var sin fil: ``spelare/<nyckel>.yaml`` pekar på
``profiler/<nyckel>.yaml`` och ``taktiker/<nyckel>.yaml``. Pekarna är fria: två
spelare kan dela profil, och samma taktik kan spelas med olika tal. Profilen är
bara en talkropp, alltså fyra parametrar med två valfria förmågor — inget om
speltaktik.

Spelarens egen profil bor i **parametrarna** (``caution``, ``statistics_trust``,
``unpredictability``, ``opponent_profiling``), inte i namnet. Namnen är neutrala med flit.
En värderande etikett som "Rackar-Rakel" säger åt modellen vem den *ska vara*,
och då spelar den en karikatyr i stället för att spela spelet.

Registret har **två baslinjer, tre varianter, två beräknande, en profil vid det
uppmätta optimumet och en som skiljer sig från den i en enda sak**:

- **Axel** är grundtaktiken: profilen `grund`, utan LLM. Han är den fasta
  mätstickan de andra jämförs mot.
- **Berit** har samma profil som Axel men använder LLM. Paret visar effekten av
  att byta beslutsmotor; speltaktiken skiljer dem också åt, `tålmodig` mot
  `default`.
- **Cecilia**, **David** och **Elsa** har var sin variantprofil som skiljer sig
  från grunden i en dimension: försiktighet, statistiktilltro respektive
  oförutsägbarhet. Alla tre har motståndarprofilering över noll, alltså en bild
  de använder. De jämförs med varandra, inte med baslinjen, eftersom de skiljer
  sig i två avseenden (den dimensionen *och* motståndarprofileringen). David
  väger bilden tyngst: statistiktilltro 0,8 mot profilering 0,2 gör att
  profileringen biter genom statistiktilltron.
- **Filip** och **Görel** spelar samma speltaktik, `beräknande`, med var sin
  profil: `studie` och `studie_variation`.
- **Helge** spelar profilen `optimum`, det optimum som simuleringsstudien pekade
  ut, med Filips och Görels speltaktik.
- **Inga** har Helges profil och skiljer sig bara i en sak: speltaktiken `listig`
  lägger en tvingad bluff där en ärlig höjning skulle ligga, i stället för på
  minsta klivet. Paret Helge/Inga mäter alltså vad klivet är värt att dölja.
- **Johan** har Davids profil och taktik, med ett enda tillägg: profilen
  `kortminne` minns bara de senaste avslöjandena.

``opponent_profiling = 0`` betyder att agenten inte använder motståndarnas
historik alls. Det är därför Axel och Berit får ``opponent_profiling = 0``.
**Bilden byggs åt dem ändå** — den finns i loggen och i analysen, men
``opponent_profile`` lämnar den aldrig till dem, så deras spel är oförändrat.

Bluffandet finns inte som parameter. I Meier måste den som slår alltid höja över
det som står, och då blir en del påståenden bluffar vad spelaren än vill. Bluffen
är ett nödvändigt ont i spelet, inte en egenskap hos profilen att skruva på.

Alla går genom samma :class:`~meier.agents.strategic.StrategicAgent`. LLM:en,
när den finns, äger draget. Repliken byggs i stället lokalt ur draget, så att
modellen aldrig behöver hitta på vad spelaren säger. Utan LLM faller agenten
tillbaka på :class:`~meier.policy.BasePolicy`.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..policy import AgentParams, BasePolicy
from ..taktik import (
    PROFILER,
    SPELARE,
    TAKTIKER,
    Taktik,
    TaktikFel,
    ladda_profilfil,
    ladda_spelarfil,
    ladda_taktik,
)
from .base import Role


@dataclass(frozen=True)
class Profile:
    """En spelare: namn, beskrivning, parametrar, speltaktik och LLM-val.

    Namn, beskrivning, parametrar och taktikval läses ur ``profiler/<nyckel>.yaml``.
    Valet av LLM står kvar i koden: det hör till serien, inte till profilen.
    """

    key: str
    name: str
    description: str
    params: AgentParams
    taktik: Taktik
    #: Profilens filnyckel. Två spelare med samma nyckel delar talkropp.
    profile_key: str = ""
    uses_llm: bool = True
    slump: bool = False

    @property
    def role(self) -> Role:
        return Role(
            key=self.key,
            name=self.name,
            description=self.description,
            style="",
            slump=self.slump,
        )

    def policy(self) -> BasePolicy:
        """Policyn med taktikens tal och regler. Räkneregeln bor i koden."""
        return BasePolicy(
            self.params,
            tal=self.taktik.tal,
            taktikregler=self.taktik.taktikregler,
            bluffkliv=self.taktik.bluffkliv,
        )


#: Presentationordningen. Filerna läses i den här ordningen, inte i
#: bokstavsordning, så att listan i gränssnittet håller sig stabil.
_ORDNING = (
    "axel",
    "berit",
    "cecilia",
    "david",
    "elsa",
    "filip",
    "görel",
    "helge",
    "inga",
    "johan",
    "slump1",
    "slump2",
    "slump3",
    "slump4",
)

#: Rollerna som spelar utan LLM. Alla andra kräver en klient.
_USES_LLM = {"axel": False}


def _bygg_roster() -> dict[str, Profile]:
    ut: dict[str, Profile] = {}
    for nyckel in _ORDNING:
        spelare = ladda_spelarfil(SPELARE / f"{nyckel}.yaml")
        profil = _läs_pekad_profil(spelare["profil"], nyckel)
        taktik = _läs_pekad_taktik(spelare["taktik"], nyckel)
        ut[nyckel] = Profile(
            key=nyckel,
            name=spelare["namn"],
            description=spelare["beskrivning"],
            params=AgentParams(**profil["params"]),
            taktik=taktik,
            profile_key=spelare["profil"],
            uses_llm=_USES_LLM.get(nyckel, True),
            slump=spelare["slump"],
        )
    # Två spelare med samma namn är en kopia, oavsett vad filerna heter. Ett
    # delat talkropp däremot är ett giltigt val, så bara namnen prövas.
    namn = [profil.name for profil in ut.values()]
    dubbletter = sorted({n for n in namn if namn.count(n) > 1})
    if dubbletter:
        raise ValueError(
            "spelarnamnen måste vara unika; dubblett: " + ", ".join(dubbletter)
        )
    return ut


def _läs_pekad_profil(profilnyckel: str, spelarnyckel: str) -> dict:
    """Profilen som spelaren pekar på, med spelarfilen angiven i felet."""
    try:
        return ladda_profilfil(PROFILER / f"{profilnyckel}.yaml")
    except TaktikFel as fel:
        raise TaktikFel(
            f"spelare/{spelarnyckel}.yaml pekar på profilen "
            f"{profilnyckel!r}, som inte går att läsa: {fel}"
        ) from None


def _läs_pekad_taktik(taktiknyckel: str, spelarnyckel: str) -> Taktik:
    """Speltaktiken som spelaren pekar på, med spelarfilen angiven i felet."""
    try:
        return ladda_taktik(TAKTIKER / f"{taktiknyckel}.yaml")
    except TaktikFel as fel:
        raise TaktikFel(
            f"spelare/{spelarnyckel}.yaml pekar på speltaktiken "
            f"{taktiknyckel!r}, som inte går att läsa: {fel}"
        ) from None


ROSTER: dict[str, Profile] = _bygg_roster()


def role_keys() -> list[str]:
    """Alla rollnycklar i registret, i presentationsordning."""
    return list(ROSTER)


def get_profile(key: str) -> Profile:
    try:
        return ROSTER[key]
    except KeyError:
        raise ValueError(
            f"Okänd roll '{key}'. Välj bland: {', '.join(ROSTER)}"
        ) from None


def make_player(key: str, *, llm=None, profile: Profile | None = None):
    """Bygg en **LLM-spelare** för ``key``.

    ``llm`` är obligatorisk för alla roller utom Axel. En LLM-spelare får aldrig
    skapas utan modell: då skulle den tyst spela grundtaktiken, och simulatorn
    skulle mäta en räkneregel i stället för modellen. Saknas klienten höjs ett
    fel, så felet syns direkt i stället för i resultatet.

    Repliken byggs alltid lokalt ur draget. Axel får aldrig en LLM — han är
    referensen utan LLM.

    Slumpen bakom ``unpredictability`` skapas inuti agenten. Den behöver ingen
    yttre styrning: varje spelare ska bete sig olika från gång till gång.
    """
    from .strategic import StrategicAgent

    profile = profile or get_profile(key)
    if not profile.uses_llm:
        if llm is not None:
            raise ValueError(
                f"{profile.name} spelar utan LLM och kan inte få någon LLM-klient."
            )
        return StrategicAgent(
            profile.role,
            profile.params,
            policy=profile.policy(),
            taktik=profile.taktik,
            profile_key=profile.profile_key,
        )

    if llm is None:
        raise ValueError(
            f"{profile.name} är en LLM-spelare och kräver en LLM-klient. "
            f"Vill du spela rollen som regelspelare använder du make_rule_player()."
        )
    return StrategicAgent(
        profile.role,
        profile.params,
        policy=profile.policy(),
        llm=llm,
        taktik=profile.taktik,
        profile_key=profile.profile_key,
    )


def make_rule_player(key: str, *, profile: Profile | None = None):
    """Bygg en **regelspelare** för ``key``: ``BasePolicy``, ingen LLM.

    Alla roller kan spelas så. Det är ett uttalat val (serien utan LLM
    ``--no-llm``), inte en reservväg: en LLM-spelare som inte svarar avbryter
    matchen i stället för att hamna här.
    """
    from .strategic import StrategicAgent

    profile = profile or get_profile(key)
    return StrategicAgent(
        profile.role,
        profile.params,
        policy=profile.policy(),
        taktik=profile.taktik,
        profile_key=profile.profile_key,
    )


def make_players(keys, *, llm_factory=None, reader_factory=None, profiles=None):
    """Bygg spelarna och den **delade** motståndarmodellen för en match.

    Returnerar ``(players, tracker)``. Alla läsande spelare pekar på samma
    tracker, så de delar bilden av motståndarna — precis som vid ett riktigt
    bord. Trackern matas av motorn (via ``Session.tracker``) i takt med att
    händelser blir offentliga.

    ``llm_factory`` kallas en gång per LLM-spelare för att ge var och en sin
    egen klient (så tokenräkningen per spelare hålls åtskild). Utan
    ``llm_factory`` byggs **regelspelare** för alla roller: det är uttalat
    utan LLM, inte en reservväg.

    ``reader_factory`` styr bedömningen för sig. Utan den får läsande spelare en
    bedömare som räknar (sekreterarens sammanställning), även när modellen väljer
    dragen. Med den får de en modell som bedömer, även när de spelar efter regler.

    Antalet spelare är fritt: ``keys`` får innehålla två eller fler roller.

    ``profiles`` ersätter registrets profiler för de nycklar den innehåller. Det
    är så en slumpspelare får sina dragna värden: registret är fast, och den
    dragna profilen gäller bara den match eller serie den drogs för.
    """
    from ..opponents import OpponentTracker

    tracker = OpponentTracker()
    players = []
    for key in keys:
        profile = (profiles or {}).get(key) or get_profile(key)
        if llm_factory is not None and profile.uses_llm:
            player = make_player(key, llm=llm_factory(), profile=profile)
        else:
            player = make_rule_player(key, profile=profile)
        from .reader import make_reader

        # Bilden byggs åt alla. Vikten avgör om spelaren får se den, inte om
        # den görs: en spelare med vikten 0 bär en bild hon aldrig tittar i.
        player.tracker = tracker
        # Bedömaren sätts alltid om, så att en spelare som väljer drag med
        # modellen ändå kan få en bedömare som räknar — och tvärtom.
        player.reader = make_reader(
            weight=profile.params.opponent_profiling,
            factory=reader_factory,
            owner=player.name,
            minne=profile.params.minne,
        )
        players.append(player)
    return players, tracker
