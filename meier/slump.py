"""Slumpspelarna: profilen dras, och taktiken dras med den.

En slumpspelare är en plats vid bordet där varken profilen eller speltaktiken är
bestämd i förväg. Vid spel dras profilens fyra tal jämnt mellan 0 och 1, och
taktikens elva tal inom de rimliga intervallen i ``docs/styrfiler.md`` avsnitt 4.
Fyra slumpspelare ger alltså fyra oberoende spelare, inte fyra varianter av
samma.

**Taktikreglerna dras inte.** De är beslut, inte vikter: alla slumpspelare spelar
de regler som taktikfilerna har i dag, och bara bluffklivet lottas mellan de två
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
from .taktik import BLUFFKLIV, TAKTIKER, Taktik, Taktikregel, Tal, ladda_taktik

#: De fyra talen som dras. Samma namn som i :class:`~meier.policy.AgentParams`.
TAL = ("caution", "statistics_trust", "unpredictability", "opponent_profiling")

#: Taktikens elva tal och de rimliga intervallen, ur ``docs/styrfiler.md``
#: avsnitt 4. Dokumentet är källan: ändras taken där ska de ändras här.
RIMLIGT: dict[str, tuple[float, float]] = {
    "synrisk_lägst": (0.0, 0.30),
    "synrisk_högst": (0.10, 0.80),
    "bluff_oppning": (0.0, 0.50),
    "kliv_ett": (0.50, 0.95),
    "kliv_mellan": (0.0, 0.30),
    "kliv_stort": (0.0, 0.20),
    "klivvikt": (0.0, 0.50),
    "avstå_titt_andel": (0.0, 1.0),
    "annans_liv_vikt": (0.20, 1.0),
    "synförsprång": (0.0, 2.0),
    "svaj_i_spelvärde": (0.0, 1.0),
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
    """En taktik med dragna tal, filernas regler och lottat bluffkliv.

    Talen dras var för sig inom sina intervall. ``synrisk_lägst`` dras under
    ``synrisk_högst``, för högre påståenden synas oftare och kravet står i
    :class:`~meier.taktik.Tal`.
    """
    rng = rng or random
    tal = {namn: round(rng.uniform(*spann), 2) for namn, spann in RIMLIGT.items()}
    låg, tak = RIMLIGT["synrisk_lägst"]
    tal["synrisk_lägst"] = round(rng.uniform(låg, min(tak, tal["synrisk_högst"])), 2)
    return Taktik(
        namn=DRAGEN,
        beskrivning=DRAGEN_BESKRIVNING,
        tal=Tal(**tal),
        taktikregler=gemensamma_regler(),
        bluffkliv=rng.choice(BLUFFKLIV),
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
