"""Speltaktik, profiler och spelare som filer.

Talen i en taktikfil styr :class:`~meier.policy.BasePolicy`; räkneregeln bor i
koden. Taktikreglerna är en platt lista som prövas före formeln. Formatet
beskrivs i ``docs/styrfiler.md``.

Bara den här modulen läser YAML. Allt som går fel blir en :class:`TaktikFel`
med filnamn och, när det går, radnummer: filerna är källan, och då måste felen
gå att laga utan att först läsa koden.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

import yaml

from . import rules

ROT = Path(__file__).resolve().parent.parent
PROFILER = ROT / "profiler"
SPELARE = ROT / "spelare"
TAKTIKER = ROT / "taktiker"

#: Spelregelversionen som taktikfilerna är skrivna mot. Ändras regeltexten ska
#: varje fil granskas i stället för att tolkas tyst mot nya regler.
SPELREGLER = "meier-2026-12"

#: Handlingarna ett undantag får välja mellan när spelaren svarar på ett påstående.
HANDLINGAR = ("syna", "skicka", "slå")

#: Hur en tvingad bluffhöjning läggs, alltså när tärningarna inte räcker till.
#: ``minsta`` tar den minsta lagliga höjningen, den billigaste lögnen.
#: ``tärning`` drar ur tärningarnas egen fördelning över de lagliga påståendena,
#: alltså samma fördelning som en ärlig höjning har.
BLUFFKLIV = ("minsta", "tärning")

#: Vad flaggan betyder, som en mening till gränssnittet.
BLUFFKLIV_MENINGAR = {
    "minsta": "En tvingad bluffhöjning är den minsta lagliga höjningen, alltså "
    "den billigaste lögnen. Klivet avslöjar den.",
    "tärning": "En tvingad bluffhöjning dras ur tärningarnas egen fördelning, "
    "alltså samma fördelning som en ärlig höjning har. Klivet avslöjar den inte.",
}

#: Fakta som bara gäller när bägaren gått ett helt varv tillbaka till den som
#: satte påståendet. De skrivs som en mening i filen och är 1 när de stämmer.
#: ``jag sade påståendet`` står utan operator; de två andra skriver sanningen om
#: påståendet som ett faktum i stället för som talet 1.
FAKTA_VARVSLUT = (
    "jag sade påståendet",
    "påståendet är falskt",
    "påståendet är sant",
)

#: Fakta som gäller när spelaren svarar på ett påstående. Att bägaren lyftes
#: syns vid bordet, så det är offentlig information och inte en gissning. Är 0
#: utanför svarsbesluten, där det inte finns någon plats att tala om.
FAKTA_SVAR = ("den som satte påståendet tittade",)

#: Alla meningar som får skrivas utan operator.
FAKTA = FAKTA_VARVSLUT + FAKTA_SVAR

#: Talen i underlaget. ``svar kvar i varvet`` är antalet spelare mellan den som
#: svarar och den som satte påståendet, den senare inräknad: 1 betyder att ett
#: pass fullbordar varvet. Tärningarna finns med flit inte här: den som svarar
#: har inte tittat.
TAL = (
    "påståendet",
    "liv",
    "vinst",
    "förlust",
    "vinstchans",
    "styrka",
    "nivå",
    "svar kvar i varvet",
)

#: Underlaget: allt en taktikregel får läsa när spelaren svarar på ett
#: påstående. Det är spelarens egna ögon plus det bordet visar — inte
#: motståndarens tärningar och inte nästa slag.
UNDERLAG = TAL + FAKTA

#: Längsta namn först, så att ett namn som är början på ett annat inte vinner.
_NAMN_LÄNGST_FÖRST = sorted(UNDERLAG, key=len, reverse=True)

_OPERATORER = ("är inte", "är", "<=", ">=", "<", ">")


class TaktikFel(ValueError):
    """En taktik- eller profilfil som inte går att läsa."""


#: Talen som säger vad spelaren antar om bordet, alltså hur ofta något händer
#: där. De ligger under ``antaganden:`` i filen.
ANTAGANDEN = (
    "synrisk_justering",
    "bluff_oppning",
    "kliv_ett",
    "kliv_mellan",
    "kliv_stort",
)

#: Talen som säger hur spelaren väger och vinglar, alltså rattarna i formeln.
#: De ligger under ``beteende:`` i filen, tillsammans med flaggan ``bluffkliv``.
BETEENDE = (
    "avstå_titt_andel",
    "annans_liv_vikt",
    "synförsprång",
    "svaj_i_spelvärde",
    "klivvikt",
)


@dataclass(frozen=True)
class Tal:
    """De tio tal som styr :class:`~meier.policy.BasePolicy`.

    Sju är andelar mellan 0 och 1. Två är spelvärden, mätta i liv: ett förväntat
    överskott, där bara skillnaden mellan två drag betyder något — nollpunkten
    är godtycklig. Ett är en justering mellan −1 och 1, det enda talet som får
    vara negativt.
    Standardvärdet är dagens spel, så en fil som utelämnar ett tal beter sig som
    förut.

    De fyra sista styr bedömningen av klivet. ``klivvikt`` 0 betyder att klivet
    inte används, och då spelar kurvan ingen roll.
    """

    synförsprång: float = 0.26
    synrisk_justering: float = 0.0
    svaj_i_spelvärde: float = 0.15
    avstå_titt_andel: float = 0.5
    annans_liv_vikt: float = 0.5
    bluff_oppning: float = 0.0
    klivvikt: float = 0.0
    kliv_ett: float = 0.0
    kliv_mellan: float = 0.0
    kliv_stort: float = 0.0

    def klivkurva(self, kliv: int) -> float:
        """Tron att påståendet är falskt, givet hur stort klivet var.

        Tre klasser: ett kliv, två till tre, och fyra eller fler. En bluff som tar
        minsta klivet syns på storleken; en som dras ur tärningarnas fördelning gör
        det inte. Kurvan är spelarens tro om hur mycket klivet betyder. Värdena är
        andelar, inte liv.
        """
        if kliv <= 1:
            return self.kliv_ett
        if kliv <= 3:
            return self.kliv_mellan
        return self.kliv_stort

    def __post_init__(self) -> None:
        for fält in fields(self):
            värde = getattr(self, fält.name)
            if isinstance(värde, bool) or not isinstance(värde, (int, float)):
                raise TaktikFel(f"talet {fält.name!r} ska vara ett tal, inte {värde!r}")
            if värde < 0 and fält.name != "synrisk_justering":
                raise TaktikFel(f"talet {fält.name!r} får inte vara negativt")
        if not -1.0 <= self.synrisk_justering <= 1.0:
            raise TaktikFel(
                "talet 'synrisk_justering' ska ligga mellan -1 och 1: -1 betyder "
                "att ingen synar, 0 som tärningarna och 1 att fler synar"
            )
        for namn in (
            "avstå_titt_andel",
            "bluff_oppning",
            "klivvikt",
            "kliv_ett",
            "kliv_mellan",
            "kliv_stort",
        ):
            if getattr(self, namn) > 1.0:
                raise TaktikFel(f"talet {namn!r} ska ligga mellan 0 och 1")
        if not 0.0 < self.annans_liv_vikt <= 1.0:
            raise TaktikFel(
                "talet 'annans_liv_vikt' ska vara större än 0 och högst 1: "
                "en motståndares liv får väga mindre än ett eget, men inte noll"
            )
        if self.klivvikt > 0.0 and not (
            self.kliv_ett or self.kliv_mellan or self.kliv_stort
        ):
            raise TaktikFel(
                "klivvikt kräver en kurva: sätt kliv_ett, kliv_mellan och "
                "kliv_stort, annars blir varje påstående säkert sant"
            )


@dataclass(frozen=True)
class Villkor:
    """Ett delvillkor: ``namn operator tal``."""

    namn: str
    operator: str
    värde: float
    text: str

    def stämmer(self, situation: dict[str, float]) -> bool:
        if self.namn not in situation:
            return False
        vänster = situation[self.namn]
        if self.operator == "är":
            return vänster == self.värde
        if self.operator == "är inte":
            return vänster != self.värde
        if self.operator == "<":
            return vänster < self.värde
        if self.operator == ">":
            return vänster > self.värde
        if self.operator == "<=":
            return vänster <= self.värde
        return vänster >= self.värde


@dataclass(frozen=True)
class Taktikregel:
    """En regel som prövas före formeln. Alla delvillkor måste stämma."""

    villkor: tuple[Villkor, ...]
    gör: str
    text: str

    def stämmer(self, situation: dict[str, float]) -> bool:
        return all(v.stämmer(situation) for v in self.villkor)


@dataclass(frozen=True)
class Taktik:
    """En inläst taktikfil."""

    namn: str
    beskrivning: str = ""
    tal: Tal = field(default_factory=Tal)
    taktikregler: tuple[Taktikregel, ...] = ()
    #: Hur en tvingad bluffhöjning läggs, en av :data:`BLUFFKLIV`.
    bluffkliv: str = "minsta"
    spelregler: str = SPELREGLER
    path: Path | None = None


class _UnikTolk(yaml.SafeLoader):
    """SafeLoader som vägrar dubblettnycklar i stället för att tyst ta den sista."""


def _unik_mapp(tolk: _UnikTolk, nod: yaml.MappingNode) -> dict:
    mapp: dict = {}
    for nyckel_nod, värde_nod in nod.value:
        nyckel = tolk.construct_object(nyckel_nod, deep=True)
        if nyckel in mapp:
            rad = nyckel_nod.start_mark.line + 1
            raise TaktikFel(f"dubblettnyckeln {nyckel!r} på rad {rad}")
        mapp[nyckel] = tolk.construct_object(värde_nod, deep=True)
    return mapp


_UnikTolk.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unik_mapp
)


def _läs_yaml(path: Path) -> dict:
    if not path.exists():
        raise TaktikFel(f"{path}: filen finns inte")
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=_UnikTolk)
    except TaktikFel as fel:
        raise TaktikFel(f"{path}: {fel}") from None
    except yaml.YAMLError as fel:
        raise TaktikFel(f"{path}: {fel}") from None
    if not isinstance(data, dict):
        raise TaktikFel(f"{path}: filen ska innehålla en mappning")
    return data


def _kräv_kända(data: dict, kända: set[str], path: Path, vad: str) -> None:
    okända = sorted(set(data) - kända)
    if okända:
        raise TaktikFel(
            f"{path}: okända nycklar i {vad}: {', '.join(okända)}. "
            f"Kända är: {', '.join(sorted(kända))}"
        )


def _tal_ur_värde(text: str, path: Path) -> float:
    if text.lower() == "meier":
        return float(rules.MEIER)
    try:
        return float(text.replace(",", "."))
    except ValueError:
        raise TaktikFel(
            f"{path}: {text!r} är varken ett tal eller Meier"
        ) from None


def _ladda_block(namn: str, data: Any, kända: set[str], path: Path) -> dict:
    """Ett av de två talblocken, med en sluten mängd nycklar."""
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise TaktikFel(f"{path}: {namn} ska vara en mappning")
    _kräv_kända(data, kända, path, namn)
    return dict(data)


def _ladda_tal(data: dict, path: Path) -> Tal:
    try:
        return Tal(**data)
    except TaktikFel as fel:
        raise TaktikFel(f"{path}: {fel}") from None
    except TypeError as fel:
        raise TaktikFel(f"{path}: {fel}") from None


def _tolka_villkor(text: str, path: Path, nummer: int) -> tuple[Villkor, ...]:
    delar = [d.strip() for d in text.split(" och ")]
    return tuple(_tolka_del(del_, path, nummer) for del_ in delar)


def _tolka_del(text: str, path: Path, nummer: int) -> Villkor:
    """Ett delvillkor, som ``namn operator tal`` eller som en mening.

    Ett namn utan operator måste vara ett faktum i :data:`FAKTA`, och då betyder
    det att faktumet gäller. ``påståendet är falskt`` skriver sanningen om
    påståendet som en mening i stället för som talet 1; det är samma sak, men
    det går att läsa utan att veta vad 1 står för.

    Namnen kan innehålla mellanslag (``svar kvar i varvet``), så namnet letas upp
    bland de kända i stället för att gissas ur texten. Längsta namnet prövas
    först, så att ett namn som är början på ett annat inte vinner.
    """
    if text in FAKTA:
        return Villkor(namn=text, operator="är", värde=1.0, text=text)
    for namn in _NAMN_LÄNGST_FÖRST:
        if not text.startswith(namn + " "):
            continue
        rest = text[len(namn) :].strip()
        operator, varde = _dela_operator(rest)
        if operator is None:
            continue
        if namn in FAKTA:
            raise TaktikFel(
                f"{path}: taktikregel {nummer}: {text!r} blandar ett faktum med "
                f"ett tal. Skriv det som en mening: {namn!r}"
            )
        return Villkor(
            namn=namn,
            operator=operator,
            värde=_tal_ur_värde(varde, path),
            text=text,
        )
    raise TaktikFel(
        f"{path}: taktikregel {nummer}: {text!r} är inte 'namn operator tal'. "
        f"Ett namn utan operator måste vara ett av: {', '.join(FAKTA)}. "
        f"Namnen i underlaget är: {', '.join(UNDERLAG)}"
    )


def _dela_operator(rest: str) -> tuple[str | None, str]:
    """Dela upp det som står efter namnet i operator och värde."""
    for operator in _OPERATORER:
        if rest.startswith(operator + " "):
            return operator, rest[len(operator) :].strip()
    return None, rest


def _kräv_att_slag_är_möjligt(
    villkor: tuple[Villkor, ...], path: Path, nummer: int
) -> None:
    """En taktikregel som slår måste binda påståendet till något att höja över.

    Regler som kräver ett faktum ur :data:`FAKTA_VARVSLUT` är fria från kravet.
    De kan bara träffa när bägaren gått ett helt varv tillbaka, och där är slaget
    alltid lagligt: över Meier är det ett omslag som börjar en ny omgång.
    Fakta ur :data:`FAKTA_SVAR` ger ingen frihet — de gäller vid vanliga svar, och
    där kan Meier inte höjas.
    """
    if any(
        del_.namn in FAKTA_VARVSLUT and del_.operator == "är" and del_.värde == 1.0
        for del_ in villkor
    ):
        return
    for del_ in villkor:
        if del_.namn == "påståendet" and del_.operator == "är":
            if not rules.higher_options(int(del_.värde)):
                raise TaktikFel(
                    f"{path}: taktikregel {nummer}: {rules.name(int(del_.värde))} är "
                    "högst, det finns inget att slå över"
                )
            return
    raise TaktikFel(
        f"{path}: taktikregel {nummer}: en regel som slår måste binda påståendet "
        "med 'påståendet är ...', annars kan den träffa Meier där inget går att höja"
    )


def _ladda_taktikregler(data: Any, path: Path) -> list[Taktikregel]:
    if data is None:
        return []
    if not isinstance(data, list):
        raise TaktikFel(f"{path}: taktikregler ska vara en lista")
    ut: list[Taktikregel] = []
    for nummer, rad in enumerate(data, start=1):
        if not isinstance(rad, dict) or set(rad) != {"om", "gör"}:
            raise TaktikFel(
                f"{path}: taktikregel {nummer} ska ha nycklarna om och gör"
            )
        text = str(rad["om"]).strip()
        gör = str(rad["gör"]).strip()
        if gör not in HANDLINGAR:
            raise TaktikFel(
                f"{path}: taktikregel {nummer}: {gör!r} är inte en handling. "
                f"Välj bland: {', '.join(HANDLINGAR)}"
            )
        villkor = _tolka_villkor(text, path, nummer)
        if gör == "slå":
            _kräv_att_slag_är_möjligt(villkor, path, nummer)
        ut.append(Taktikregel(villkor=villkor, gör=gör, text=text))
    return ut


def _ladda_bluffkliv(data: Any, path: Path) -> str:
    if data is None:
        return "minsta"
    namn = str(data).strip().lower()
    if namn not in BLUFFKLIV:
        raise TaktikFel(
            f"{path}: bluffkliv {data!r} är okänt. Kända är: {', '.join(BLUFFKLIV)}"
        )
    return namn


def ladda_taktik(path: str | Path) -> Taktik:
    """Läs en taktikfil och pröva den mot formatet."""
    path = Path(path)
    data = _läs_yaml(path)
    _kräv_kända(
        data,
        {
            "namn",
            "spelregler",
            "beskrivning",
            "antaganden",
            "beteende",
            "taktikregler",
        },
        path,
        "taktiken",
    )
    version = str(data.get("spelregler") or SPELREGLER)
    if version != SPELREGLER:
        raise TaktikFel(
            f"{path}: taktiken är skriven för spelreglerna {version!r}, "
            f"simulatorn har {SPELREGLER!r}"
        )
    antaganden = _ladda_block("antaganden", data.get("antaganden"), set(ANTAGANDEN), path)
    beteende = _ladda_block(
        "beteende", data.get("beteende"), set(BETEENDE) | {"bluffkliv"}, path
    )
    bluffkliv = _ladda_bluffkliv(beteende.pop("bluffkliv", None), path)
    return Taktik(
        namn=str(data.get("namn") or path.stem),
        beskrivning=str(data.get("beskrivning") or "").strip(),
        tal=_ladda_tal({**antaganden, **beteende}, path),
        taktikregler=tuple(_ladda_taktikregler(data.get("taktikregler"), path)),
        bluffkliv=bluffkliv,
        spelregler=version,
        path=path,
    )


#: Profilens tal i filen, och vilken parameter de motsvarar i koden.
PROFIL_NYCKLAR = {
    "försiktighet": "caution",
    "statistiktilltro": "statistics_trust",
    "oförutsägbarhet": "unpredictability",
    "motståndarprofilering": "opponent_profiling",
}

#: De två profilvärden som inte är andelar: förutseendet 0–1 och minnet i antal.
#: De är valfria, för standarden är "inget förutseende" och "hela serien i minnet".
PROFIL_FÖRMÅGOR = ("förutseende", "minne")


def _ladda_profilblock(block: Any, path: Path) -> dict[str, float | int]:
    """Profilens tal: de fyra andelarna och de två valfria förmågorna."""
    if not isinstance(block, dict):
        raise TaktikFel(
            f"{path}: talen ska vara ett block med de fyra talen under sig"
        )
    _kräv_kända(block, set(PROFIL_NYCKLAR) | set(PROFIL_FÖRMÅGOR), path, "profilen")
    params: dict[str, float | int] = {}
    for svensk, engelsk in PROFIL_NYCKLAR.items():
        if svensk not in block:
            raise TaktikFel(f"{path}: talen saknar {svensk}")
        värde = block[svensk]
        if isinstance(värde, bool) or not isinstance(värde, (int, float)):
            raise TaktikFel(f"{path}: {svensk} ska vara ett tal, inte {värde!r}")
        if not 0.0 <= float(värde) <= 1.0:
            raise TaktikFel(f"{path}: {svensk} ska ligga mellan 0 och 1")
        params[engelsk] = float(värde)
    if "förutseende" in block:
        värde = block["förutseende"]
        if isinstance(värde, bool) or not isinstance(värde, (int, float)):
            raise TaktikFel(f"{path}: förutseende ska vara ett tal, inte {värde!r}")
        if not 0.0 <= float(värde) <= 1.0:
            raise TaktikFel(f"{path}: förutseende ska ligga mellan 0 och 1")
        params["förutseende"] = float(värde)
    if "minne" in block:
        värde = block["minne"]
        if isinstance(värde, bool) or not isinstance(värde, int):
            raise TaktikFel(f"{path}: minne måste vara ett heltal, fick {värde!r}")
        if värde <= 0:
            raise TaktikFel(f"{path}: minne måste vara större än 0, fick {värde!r}")
        params["minne"] = värde
    return params


def ladda_profilfil(path: str | Path) -> dict:
    """Läs en profilfil: namn, beskrivning och talen.

    Profilen är bara en **talkropp**. Vilken speltaktik spelaren har hör inte
    hit; det står i spelarfilen. Filnamnet är profilens identitet, och spelarna
    pekar på det.

    ``talen:`` bär de fyra andelarna 0–1, som alla måste finnas: ett block som
    finns ska vara komplett. ``förutseende`` och ``minne`` får stå där också, men
    behöver inte — utan dem spelar profilen utan förutseende och minns hela
    serien.
    """
    path = Path(path)
    data = _läs_yaml(path)
    _kräv_kända(data, {"namn", "beskrivning", "talen"}, path, "profilen")
    namn = data.get("namn")
    if not isinstance(namn, str) or not namn.strip():
        raise TaktikFel(f"{path}: profilen ska ha ett namn, inte {namn!r}")
    return {
        "namn": namn.strip(),
        "beskrivning": str(data.get("beskrivning") or "").strip(),
        "params": _ladda_profilblock(data.get("talen"), path),
    }


def ladda_spelarfil(path: str | Path) -> dict:
    """Läs en spelarfil: namn, beskrivning och pekarna.

    ``profil:`` pekar på en fil i ``profiler/`` och ``speltaktik:`` på en fil i
    ``taktiker/``, båda med filnamnet som nyckel. Pekarna prövas när registret
    byggs, för det är först då som alla tre filslagen läses tillsammans.
    """
    path = Path(path)
    data = _läs_yaml(path)
    _kräv_kända(
        data,
        {"spelarnamn", "beskrivning", "profil", "speltaktik", "slump"},
        path,
        "spelaren",
    )
    saknade = {"spelarnamn", "profil"} - set(data)
    if saknade:
        raise TaktikFel(f"{path}: spelaren saknar {', '.join(sorted(saknade))}")
    namn = data["spelarnamn"]
    if not isinstance(namn, str) or not namn.strip():
        raise TaktikFel(f"{path}: spelarnamn ska vara ett namn, inte {namn!r}")
    pekare: dict[str, str] = {}
    for nyckel, standard in (("profil", None), ("speltaktik", "default")):
        värde = data.get(nyckel, standard)
        if not isinstance(värde, str) or not värde.strip():
            raise TaktikFel(
                f"{path}: {nyckel} ska vara nyckeln till en fil, inte {värde!r}"
            )
        pekare[nyckel] = värde.strip()
    return {
        "namn": namn.strip(),
        "beskrivning": str(data.get("beskrivning") or "").strip(),
        "profil": pekare["profil"],
        "taktik": pekare["speltaktik"],
        "slump": bool(data.get("slump", False)),
    }


#: Läsbart namn, enhet och en mening per tal, så att siffran går att förstå
#: utan att läsa formeln. ``{v}`` blir talet, ``{p}`` samma tal i procent.
MENINGAR: dict[str, tuple[str, str, str]] = {
    "synrisk_justering": (
        "Justering av risken att bli synad",
        "andel",
        "Hur ofta nästa spelare synar följer tärningarna och justeras med {p} %. "
        "Noll betyder som tärningarna, −100 % att ingen synar, och positiva tal "
        "att fler synar.",
    ),
    "avstå_titt_andel": (
        "Avstå titt, andel",
        "andel",
        "Spelaren får titta på tärningarna varje gång den höjer. Spelaren avstår "
        "ibland för att vara svår att genomskåda: chansen är oförutsägbarheten gånger {p} %.",
    ),
    "annans_liv_vikt": (
        "Värdet av annans liv",
        "andel",
        "Ett liv som en motståndare förlorar räknas som {p} % av ett eget.",
    ),
    "bluff_oppning": (
        "Bluff vid öppning",
        "andel",
        "Spelaren räknar med att en öppning är en bluff i {p} % av fallen.",
    ),
    "klivvikt": (
        "Klivvikt",
        "andel",
        "Klivet flyttar tron på att påståendet är falskt med {p} % vikt. "
        "Noll betyder att klivet inte används.",
    ),
    "kliv_ett": (
        "Ett kliv",
        "andel",
        "Ett kliv över det förra påståendet är en bluff i {p} % av fallen.",
    ),
    "kliv_mellan": (
        "Två till tre kliv",
        "andel",
        "Två eller tre kliv över det förra påståendet är en bluff i {p} % av fallen.",
    ),
    "kliv_stort": (
        "Fyra kliv eller mer",
        "andel",
        "Fyra kliv eller mer över det förra påståendet är en bluff i {p} % av fallen.",
    ),
    "synförsprång": (
        "Synförsprång",
        "liv",
        "En syn får högst {v} liv i försprång, vid försiktighet 0. "
        "Halva vid försiktighet 0,5, inget vid 1.",
    ),
    "svaj_i_spelvärde": (
        "Slumpmarginal för spelvärde",
        "liv",
        "Slumpen kan rubba spelvärdena med upp till {v} liv när oförutsägbarheten är full.",
    ),
}


def svenskt_tal(värde: float, enhet: str) -> str:
    """Talet som en svensk skriver det, med enhet."""
    if enhet == "andel":
        # Typografiskt minustecken: bara justeringen kan vara negativ.
        return f"{round(värde * 100)} %".replace("-", "−")
    return f"{värde:.2f}".replace(".", ",") + f" {enhet}"


#: Presentationsordningen: andelarna först, sedan spelvärdena, i den ordning
#: beslutet fattas. Gränssnittet visar talen i den här ordningen.
ORDNING = ANTAGANDEN + BETEENDE


def tal_rader(tal: Tal) -> list[dict]:
    """Talen som rader till gränssnittet: namn, värde, enhet, mening och block."""
    rader: list[dict] = []
    for nyckel in ORDNING:
        värde = getattr(tal, nyckel)
        namn, enhet, mening = MENINGAR[nyckel]
        tal_text = f"{värde:.2f}".replace(".", ",")
        rader.append(
            {
                "nyckel": nyckel,
                "namn": namn,
                "värde": värde,
                "enhet": enhet,
                "visas": svenskt_tal(värde, enhet),
                "mening": mening.format(v=tal_text, p=f"{round(värde * 100)}".replace("-", "−")),
                "block": "antaganden" if nyckel in ANTAGANDEN else "beteende",
            }
        )
    return rader


#: Talen som en LLM-spelare får se. De säger något om bordet eller om vad
#: spelaren får göra, alltså sådant modellen kan resonera om.
TILL_PROMPTEN = (
    "synrisk_justering",
    "avstå_titt_andel",
    "annans_liv_vikt",
    "bluff_oppning",
)

#: Talen som stannar i mekaniken, med skälet. De är trösklar och amplituder i
#: formeln; som text blir de regler modellen följer i stället för att spela.
BARA_MEKANIK = {
    "klivvikt": "hur tungt klivet väger i tron, inte en egenskap modellen resonerar om",
    "kliv_ett": "en andel i tron, inte en regel modellen följer",
    "kliv_mellan": "en andel i tron, inte en regel modellen följer",
    "kliv_stort": "en andel i tron, inte en regel modellen följer",
    "synförsprång": "försprång i formeln, inte en egenskap modellen kan resonera om",
    "svaj_i_spelvärde": "slumpens storlek i spelvärde; modellen räknar inte spelvärde",
}


def taktik_text(taktik: "Taktik") -> str:
    """Taktiken i ord, för systemprompten.

    Samma meningar som taktikfliken visar, så att gränssnittet och prompten
    aldrig kan säga olika saker om samma tal. ``undantag`` tas aldrig med: de är
    färdiga beslut, och att lämna dem till modellen vore att lämna över
    beslutstabellen.
    """
    delar: list[str] = []
    beskrivning = " ".join(taktik.beskrivning.split())
    if beskrivning:
        delar.append(beskrivning)
    delar.append(BLUFFKLIV_MENINGAR[taktik.bluffkliv])
    for rad in tal_rader(taktik.tal):
        if rad["nyckel"] in TILL_PROMPTEN:
            delar.append(rad["mening"])
    return "\n".join(delar)
