"""Slumpspelarna: profilen dras om, och taktiken väljs ur högen.

En slumpspelare är en plats vid bordet där profilen inte är bestämd i förväg.
Vid spel dras de fyra talen jämnt mellan 0 och 1, med två decimaler, och en av
taktikerna i ``taktiker/`` väljs med samma sannolikhet. Fyra slumpspelare ger
alltså fyra oberoende profiler, inte fyra varianter av samma.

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
from .taktik import TAKTIKER, Taktik, ladda_taktik

#: De fyra talen som dras. Samma namn som i :class:`~meier.policy.AgentParams`.
TAL = ("caution", "statistics_trust", "unpredictability", "opponent_profiling")


@lru_cache(maxsize=1)
def taktikerna() -> tuple[Taktik, ...]:
    """Alla taktiker i ``taktiker/``, lätta en gång.

    Läses ur katalogen och inte ur en lista i koden, så att en ny taktikfil blir
    valbar utan att någon kod ändras.
    """
    return tuple(ladda_taktik(path) for path in sorted(TAKTIKER.glob("*.yaml")))


def är_slump(keys) -> bool:
    """Finns det minst en slumpspelare bland nycklarna?"""
    return any(ROSTER[key].slump for key in keys if key in ROSTER)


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
        taktik=rng.choice(taktikerna()),
        profile_key="dragen",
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
