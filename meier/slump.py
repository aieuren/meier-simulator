"""Slumpspelarna: profilen dras, och taktiken dras med den.

En slumpspelare är en plats vid bordet där varken profilen eller speltaktiken är
bestämd i förväg. Vid spel dras profilens tre tal jämnt mellan 0 och 1, och
taktikens fem tal inom de rimliga intervallen i ``docs/styrfiler.md`` avsnitt 4.
Fyra slumpspelare ger alltså fyra oberoende spelare, inte fyra varianter av
samma.

**Taktikreglerna dras inte.** De är beslut, inte vikter: alla slumpspelare spelar
de regler som taktikfilerna har i dag, och bara sättet att bluffa lottas mellan de två
värdena. Hur reglerna ska hanteras för slumpspelare är en öppen fråga, se
``docs/att-gora.md``.

**När draget görs** är det som skiljer de två lägena:

- En enskild match drar nytt varje gång. Spelaren är en ny spelare varje match.
- En serie drar **en gång**, innan första matchen, och behåller värdena hela
  serien. Annars vore seriens siffror ett medelvärde över slumpade profiler, och
  då gick det inte att säga vilken profil som spelade.

Draget är inte seedat. Det går inte att spela om en match och få samma profil;
underlaget är serien och statistiken över tid, inte en enstaka match.
"""

from __future__ import annotations

import random
from functools import lru_cache

from .agents.roster import ROSTER, Profile
from .policy import AgentParams
from .taktik import SÄTT_ATT_BLUFFA, TAKTIKER, Taktik, Taktikregel, Tal, ladda_taktik

#: De tre talen som dras. Samma namn som i :class:`~meier.policy.AgentParams`.
TAL = ("försiktighet", "oförutsägbarhet", "motståndarkoll")

#: Taktikens fem tal och de rimliga intervallen, ur ``docs/styrfiler.md``
#: avsnitt 4. Dokumentet är källan: ändras taken där ska de ändras här.
RIMLIGT: dict[str, tuple[float, float]] = {
    "justering_av_risken_att_bli_synad": (-0.80, 1.0),
    "antagen_bluffrisk_i_öppningen": (0.0, 0.50),
    "misstro_mot_små_höjningar": (0.0, 1.0),
    "andel_slag_utan_titt": (0.0, 1.0),
    "värdet_av_annans_liv": (0.20, 1.0),
}

#: Namnet en dragen taktik bär i protokollet. Ingen fil heter så.
DRAGEN = "dragen"

#: Beskrivningen som följer med den dragna taktiken ut i gränssnitt och prompt.
DRAGEN_BESKRIVNING = (
    "Talen är dragna inom rimliga intervall, inte valda. Reglerna är "
    "slumpspelarnas gemensamma."
)


@lru_cache(maxsize=1)
def taktikerna() -> tuple[Taktik, ...]:
    """Alla taktiker i ``taktiker/``, lätta en gång.

    Läses ur katalogen och inte ur en lista i koden, så att en ny taktikfil blir
    valbar utan att någon kod ändras.
    """
    return tuple(ladda_taktik(path) for path in sorted(TAKTIKER.glob("*.yaml")))


@lru_cache(maxsize=1)
def gemensamma_regler() -> tuple[Taktikregel, ...]:
    """Alla taktikregler som filerna har i dag, en gång var och i filordning.

    Slumpspelarna har ingen egen fil, så de får de regler som finns. En ny regel
    i en taktikfil gäller därför slumpspelarna också, utan att skrivas av här.
    """
    ut: list[Taktikregel] = []
    for taktik in taktikerna():
        for regel in taktik.taktikregler:
            if regel not in ut:
                ut.append(regel)
    return tuple(ut)


def är_slump(keys) -> bool:
    """Finns det minst en slumpspelare bland nycklarna?"""
    return any(ROSTER[key].slump for key in keys if key in ROSTER)


def drag_taktik(*, rng: random.Random | None = None) -> Taktik:
    """En taktik med dragna tal, filernas regler och lottat sätt_att_bluffa.

    Talen dras var för sig inom sina intervall. ``justering_av_risken_att_bli_synad`` dras
    mellan −0,8 och 1: slumpspelaren är aldrig så misstänksam att ingen synar
    någonsin, men kan vara mer misstänksam än någon av taktikfilerna.
    """
    rng = rng or random
    tal = {namn: round(rng.uniform(*spann), 2) for namn, spann in RIMLIGT.items()}
    return Taktik(
        namn=DRAGEN,
        beskrivning=DRAGEN_BESKRIVNING,
        tal=Tal(**tal),
        taktikregler=gemensamma_regler(),
        sätt_att_bluffa=rng.choice(SÄTT_ATT_BLUFFA),
    )


def drag_profil(profil: Profile, *, rng: random.Random | None = None) -> Profile:
    """Samma spelare med dragna tal och dragen taktik.

    Den dragna profilen pekar inte på någon fil: talen finns bara i den här
    matchen, så ``profile_key`` blir ``dragen`` i stället för spelarens pekare.
    """
    rng = rng or random
    tal = {namn: round(rng.uniform(0.0, 1.0), 2) for namn in TAL}
    return Profile(
        key=profil.key,
        name=profil.name,
        description=profil.description,
        params=AgentParams(**tal),
        taktik=drag_taktik(rng=rng),
        profile_key=DRAGEN,
        uses_llm=profil.uses_llm,
        slump=True,
    )


def drag_profiler(keys, *, rng: random.Random | None = None) -> dict[str, Profile]:
    """Dra om profilerna för de nycklar som är slumpspelare.

    Andra nycklar lämnas utanför, så att registrets fasta profiler gäller dem.
    """
    rng = rng or random
    ut: dict[str, Profile] = {}
    for key in keys:
        profil = ROSTER.get(key)
        if profil is not None and profil.slump:
            ut[key] = drag_profil(profil, rng=rng)
    return ut
