"""Spelaragent där **LLM:en fattar besluten** och koden bara dömer.

Uppdelningen är hela poängen:

- :mod:`meier.agents.legality` äger reglerna. Den räknar upp vilka drag som är
  lagliga i ett givet läge.
- :mod:`meier.agents.profile_text` beskriver profilen i ord, så att ``caution``,
  ``statistics_trust``, ``unpredictability`` och ``opponent_profiling`` blir en människa att
  spela som — inte tal i en formel.
- LLM:en väljer drag bland de lagliga. Den får aldrig bryta mot reglerna, men
  den bestämmer själv vad den vill göra.

En tidigare version gjorde tvärtom: :class:`~meier.policy.BasePolicy` räknade
fram draget och LLM:en formulerade bara repliken. Då blev varje spelare samma
algoritm med olika konstanter, och modellen fick aldrig påverka påståendevalet.

**Ingen reservväg.** En agent med LLM-klient får tre försök per beslut. Ger
modellen inget användbart svar höjs :class:`~meier.llm.LLMError` och matchen
avbryts. Att tyst falla tillbaka på en räkneregel skulle se ut som ett
modellsvar men vara något annat, och då mäter simulatorn fel sak.

Utan LLM-klient är agenten i stället en **regelspelare**:
:class:`~meier.policy.BasePolicy` väljer draget. Det är ``axel`` (referensen
utan LLM) och flaggan ``--no-llm``. Det är ett uttalat val,
aldrig en nödlösning. Kravet på Axel är att taktiken inte innehåller någon LLM
— inte att varje drag är reproducerbart in i minsta slumpval.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Callable

from .. import rules
from ..llm import LLMClient, LLMError, parse_json_object
from ..opponents import OpponentProfile, OpponentTracker
from ..policy import CALL_ODDS, OPENING, AgentParams, BasePolicy
from ..taktik import Taktik, taktik_text
from ..tableview import TableView
from .. import legality
from . import profile_text
from .rules_text import CRITERIA, RULES
from .base import Agent, Role
from .player import ActionDecision, Announcement
from .reader import OpponentReader, make_reader

#: Antal försök en LLM-spelare får per beslut innan matchen avbryts.
#:
#: Tre är nog för att ett tillfälligt slarvigt svar ska räddas, men få nog att
#: ett systematiskt fel upptäcks snabbt. Vi vill inte spela vidare på en modell
#: som inte kan svara: då mäter simulatorn en räkneregel i stället för modellen.
DECISION_ATTEMPTS = 3

class StrategicAgent(Agent):
    """En Meier-spelare som låter LLM:en fatta alla beslut.

    ``tracker`` är valfri och ger agenten en bild av motståndarna. Bilden
    beskrivs i ord för modellen; den matas aldrig in i en formel.

    ``llm`` avgör vilken sorts spelare agenten är. Med en klient är den en
    LLM-spelare: modellen äger draget, och ett uteblivet svar avbryter matchen.
    Utan klient är den en regelspelare som väljer enligt
    :class:`~meier.policy.BasePolicy`, nätverksfritt. Det är ``axel``s läge.
    """

    def __init__(
        self,
        role: Role,
        params: AgentParams,
        *,
        tracker: OpponentTracker | None = None,
        policy: BasePolicy | None = None,
        llm: LLMClient | None = None,
        reader: OpponentReader | None = None,
        taktik: Taktik | None = None,
        profile_key: str = "",
    ):
        self.role = role
        self.llm = llm
        self.params = params
        #: Taktiken som underlag. Modellen får läsa den, men aldrig överta den.
        self.taktik = taktik
        #: Profilens filnyckel, för protokollet. Tom när spelaren inte har någon.
        self.profile_key = profile_key
        self.tracker = tracker
        self.policy = policy or BasePolicy(
            params, bluffkliv=taktik.bluffkliv if taktik else "minsta"
        )
        self.reader = reader or make_reader(
            weight=params.opponent_profiling,
            llm=llm,
            owner=role.name,
            minne=params.minne,
        )
        #: Senaste profilen per motståndare, för insyn i loggen.
        self.profiles: dict[str, OpponentProfile] = {}
        #: Källa till bordets läge, satt av sessionen. Utan den får modellen
        #: ingen historik och ser bara det som står i den aktuella uppgiften.
        self.table_source: Callable[[], TableView] | None = None

    # -- Prompt -----------------------------------------------------------
    def system_prompt(self) -> str:
        return (
            f"Du spelar tärningsspelet Meier som {self.role.name}.\n"
            f"{self.role.description}\n\n"
            "DIN SPELSTIL\n"
            f"{profile_text.describe(self.params)}\n\n"
            f"{self._taktik_avsnitt()}"
            "REGLER\n"
            f"{RULES}\n\n"
            f"{CRITERIA}\n\n"
            "Terminologi: säg alltid 'påstående' när du talar om "
            "det du säger.\n\n"
            "Du fattar själv alla beslut. Du får bara välja bland de lagliga "
            "alternativ som anges i uppgiften. Svara alltid med JSON."
        )

    def _taktik_avsnitt(self) -> str:
        """Taktiken som underlag, eller tom sträng om agenten inte har någon.

        Talen i taktiken beskriver bordet och vad spelaren får göra. Trösklarna
        i samma fil stannar i :class:`~meier.policy.BasePolicy`; se
        :data:`~meier.taktik.BARA_MEKANIK`.
        """
        if self.taktik is None:
            return ""
        text = taktik_text(self.taktik)
        if not text:
            return ""
        return (
            "DIN SPELTAKTIK\n"
            "Så spelar den spelare du är, och så ser den på bordet:\n"
            f"{text}\n\n"
        )

    # -- Motståndarbild ---------------------------------------------------
    def opponent_profile(self, opponent: str | None) -> OpponentProfile | None:
        """Motståndarprofilen för ``opponent``, eller ``None`` om ingen bedömning.

        Utan läsande agent (``axel``), utan motståndare eller utan tracker finns
        ingen bild. ``opponent_profiling = 0`` stänger av **användningen**: bilden
        byggs och sparas, men lämnas aldrig ut härifrån.

        Bilden är den spelaren hade med sig in i matchen. Den räknas aldrig om
        mitt i partiet; det görs i :meth:`assess_opponents` när matchen är slut.
        """
        if self.tracker is None or opponent is None or self.params.opponent_profiling <= 0.0:
            return None
        profile = self.reader.profile(self.tracker, opponent)
        if profile is not None:
            self.profiles[opponent] = profile
        return profile

    def refresh_profiles(self) -> None:
        """Läs in bilden från förra matchslutet, oförändrad."""
        if self.tracker is None or self.params.opponent_profiling <= 0.0:
            return
        self.profiles = dict(self.reader.assessed(self.tracker))

    def assess_opponents(self, opponents: list[str]) -> None:
        """Gör om bilden av motståndarna. Anropas en gång, när matchen är slut.

        Görs även när ``opponent_profiling`` är 0. Bilden sparas då i bordets
        minne utan att spelaren någonsin får den: :meth:`opponent_profile`
        lämnar den inte vidare, så dragen är oförändrade. Det är skillnaden
        mellan att **göra** en bedömning och att **använda** den.
        """
        if self.tracker is None:
            return
        # Bilden sparas hos alla, även den med vikten 0: den hör till bordets
        # minne och till loggen. Dörren till den är ``opponent_profile``, och
        # den är stängd vid vikten 0 — därför är spelet oförändrat.
        self.profiles = self.reader.assess(
            self.tracker, [n for n in opponents if n != self.name]
        )

    def _opponent_note(self, opponent: str | None) -> str:
        """Motståndaren i ord, om agenten har läst den. Annars tom sträng."""
        profile = self.opponent_profile(opponent)
        if profile is None:
            return ""
        text = profile_text.describe_opponent(
            kind=profile.kind,
            call_rate=profile.call_rate,
            bluff_rate=profile.bluff_rate,
            call_confidence=profile.call_confidence,
            bluff_confidence=profile.bluff_confidence,
            predictability=profile.predictability,
            traits=profile.describe_traits(),
        )
        # En spelare som bedömer noga får också veta hur mycket bilden bör väga.
        # Utan den raden behandlar modellen en tunn gissning som ett faktum.
        if self.params.opponent_profiling < 0.35:
            text += " Du litar mest på ditt eget spel och tar hennes vanor med en nypa salt."
        elif self.params.opponent_profiling >= 0.6:
            text += " Du är van att läsa motståndare och låter hennes vanor styra dina val."
        return f"\nMOTSTÅNDAREN {opponent}\n{text}\n"

    def _opponent_prior(self, claim: int, opponent: str | None) -> float | None:
        """Påståendespecifik tro, justerad för motståndaren — eller None (bordet).

        Används bara av regelspelaren (``llm is None``). LLM:en får motståndaren
        i ord i stället.
        """
        if self.tracker is None or self.params.opponent_profiling <= 0.0:
            return None
        base = self.tracker.level_bluff_rate(claim)
        profile = self.opponent_profile(opponent)
        if profile is None:
            return base
        factor = self.tracker.bluff_factor(profile, claim=claim)
        # Hur mycket bilden får styra beror både på hur duktig spelaren är på
        # att läsa (``opponent_profiling``) och på hur läsbar motståndaren bedöms vara
        # (``predictability``). Mot en oläsbar motståndare hjälper ingen
        # skicklighet, och då lutar spelaren mot bordets genomsnitt i stället.
        trust = self.tracker.read_trust(profile, self.params.opponent_profiling)
        factor = 1.0 + trust * (factor - 1.0)
        return min(0.95, base * factor)

    # -- Bordet och oddsen ------------------------------------------------
    def _table(self) -> TableView | None:
        """Bordets läge just nu, om sessionen har gett agenten en källa."""
        return self.table_source() if self.table_source is not None else None

    def _table_note(self) -> str:
        """Liv, omgångsnummer och de senaste omgångarna — bara det bordet såg."""
        table = self._table()
        if table is None:
            return ""
        delar = [f"Omgång {table.round} i matchen."]
        if table.lives:
            liv = ", ".join(
                f"{namn} {antal}" if antal > 0 else f"{namn} ute"
                for namn, antal in table.lives
            )
            delar.append(f"Liv: {liv}.")
        if table.events:
            delar.append("Senaste omgångarna:")
            delar += [f"- {händelse.text}" for händelse in table.events]
        return "BORDET\n" + "\n".join(delar)

    @staticmethod
    def _situation_note(opponent: str | None, situation: str | None) -> str:
        """Hur påståendet restes, i ord.

        Öppningen är den enda där spelaren kunde säga sanningen gratis, så den
        måste modellen känna igen. Utan raden behandlas en öppning som vilket
        påstående som helst.
        """
        namn = opponent or "Motståndaren"
        return {
            OPENING: f"{namn} öppnade omgången: bägaren var hos {namn}, som tittade "
            "och kunde säga sanningen gratis.",
            "tittad": f"{namn} slog bägaren och tittade på tärningarna innan "
            "påståendet sades.",
            "otittad": f"{namn} slog bägaren och sa påståendet utan att titta, så "
            f"{namn} visste inte vad tärningarna visade.",
            "tvingad": f"{namn} måste höja: bägaren hade gått ett helt varv tillbaka.",
        }.get(situation or "", "")

    @staticmethod
    def _odds_note(claim: int) -> str:
        """Vad en syn på påståendet är värd: tärningarna, liven som står på spel och brytpunkten."""
        odds = CALL_ODDS[claim]
        if odds.p_win <= 0.0:
            return (
                "VAD EN SYN ÄR VÄRD\n"
                f"Tärningarna kan aldrig visa lägre än {rules.name(claim)}, så en syn "
                "på det kan inte vinna."
            )
        return "\n".join(
            [
                "VAD EN SYN ÄR VÄRD",
                f"Tärningarna visar lägre än {rules.name(claim)} i "
                f"{round(odds.p_win * 100)} % av alla kast. Då vinner synaren.",
                f"Vinner synen förlorar den som påstod {odds.l_win:.1f} liv. "
                f"Förlorar synen förlorar du {odds.l_lose:.1f} liv.",
                "Brytpunkten: synen lönar sig om du tror att påståendet är falskt "
                f"oftare än {round(odds.q_star() * 100)} % av gångerna.",
            ]
        )

    # -- LLM-anropet -------------------------------------------------------
    def _ask(
        self,
        context: str,
        parse: Callable[[dict], tuple[Any | None, str]],
        *,
        decision: str,
    ) -> tuple[Any, str]:
        """Fråga modellen och tolka svaret. Ger upp genom att **avbryta matchen**.

        Det finns ingen reservpolicy. En LLM-spelare som inte kan svara får inte
        tyst spela vidare som Axel, för då mäter simulatorn fel sak: vi tror att
        vi mäter modellens spel men mäter en räkneregel. Därför höjs
        :class:`~meier.llm.LLMError` i stället, och matchen avbryts.

        ``parse`` returnerar ``(värde, motivering)``, där ``värde`` är ``None`` om
        svaret inte gick att använda. Ett oanvändbart svar får **tre** försök med
        besked om vad som var fel. Ett transportfel avbryter direkt: klienten har
        redan gjort sina egna omförsök, och att vänta igen kan ta minuter.

        ``decision`` är beslutet som frågan gäller ("påstående", "syn" …), så att
        avbrottet går att läsa i efterhand.
        """
        if self.llm is None:
            raise LLMError(
                f"{self.role.name} är en LLM-spelare men har ingen LLM-klient. "
                f"Beslutet '{decision}' kan inte fattas, och matchen avbryts."
            )

        prompt = context
        reason = ""
        for _ in range(DECISION_ATTEMPTS):
            try:
                raw = self.llm.complete(self.system_prompt(), prompt, json_mode=True)
            except LLMError as exc:
                # Transportfel: klienten har redan gjort sina omförsök.
                raise LLMError(
                    f"{self.role.name} fick inget svar från LLM vid '{decision}': {exc}"
                ) from exc

            try:
                data = parse_json_object(raw)
            except LLMError:
                # Otydbar JSON är ett oanvändbart svar, inte ett transportfel.
                data = {}
            value, reason = parse(data)
            if value is not None:
                return value, reason
            prompt = (
                f"{context}\n\nDITT FÖRRA SVAR DUGER INTE. {reason}\n"
                "Välj ett av de lagliga alternativen ovan."
            )

        raise LLMError(
            f"{self.role.name} gav inget användbart svar vid '{decision}' efter "
            f"{DECISION_ATTEMPTS} försök ({reason}). Matchen avbryts."
        )

    @staticmethod
    def _as_claim(value: object) -> int | None:
        """Tolka ett påstående ur modellens svar, som heltal eller siffror i text."""
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value
        if isinstance(value, str):
            digits = "".join(ch for ch in value if ch.isdigit())
            if digits:
                return int(digits)
        return None

    def _parse_claim(self, data: dict, legal: list[int]) -> tuple[int | None, str]:
        claim = self._as_claim(data.get("claim"))
        if claim is None:
            return None, "Du angav inget påstående."
        if claim not in legal:
            # Påståendet citeras inte tillbaka: modellen upprepar då gärna sitt eget fel.
            return None, (
                "Svaret var inte ett av de lagliga påståendena. Lagliga påståenden: "
                f"{', '.join(rules.name(v) for v in legal)}."
            )
        return claim, str(data.get("reasoning") or "").strip()

    # -- Beslut 1: påståendet (spelaren ser tärningarna) -------------------
    def announce(
        self,
        dice: tuple[int, int],
        *,
        previous_claim: int | None = None,
        opponent: str | None = None,
    ) -> Announcement:
        """Vilket påstående säger spelaren, givet vad tärningarna visar?"""
        shown = rules.read_dice(*dice)
        legal = legality.legal_claims(shown=shown, previous_claim=previous_claim)
        context = self._claim_context(dice, shown, previous_claim, legal, opponent)
        if self.llm is None:
            # Regelspelaren (axel): taktiken är BasePolicy, ingen LLM.
            decision = self.policy.decide_claim(shown, previous_claim=previous_claim)
            claim, reason = decision.claim, decision.reason
        else:
            claim, reason = self._ask(
                context, lambda d: self._parse_claim(d, legal), decision="påstående"
            )

        return Announcement(
            dice=(dice[0], dice[1]),
            shown=shown,
            claim=claim,
            truth=rules.is_true_claim(claim, shown),
            line=self._say(claim),
            reasoning=reason,
            role=self.role.key,
            proposed=claim,
        )

    def _claim_context(
        self,
        dice: tuple[int, int],
        shown: int,
        previous_claim: int | None,
        legal: list[int],
        opponent: str | None,
    ) -> str:
        lines = [
            "TÄRNINGSLAGET",
            f"Du har skakat bägaren och tittat i smyg: tärning {dice[0]} och {dice[1]}.",
            f"Det visar {rules.name(shown)}.",
            self._opponent_note(opponent),
        ]
        bord = self._table_note()
        if bord:
            lines += ["", bord]
        if previous_claim is None:
            lines += ["", "DET ÄR DU SOM BÖRJAR OMGÅNGEN."]
        else:
            lines += [
                "",
                "SITUATIONEN",
                f"Bägaren har gått ett helt varv tillbaka till dig och du måste höja "
                f"över {rules.name(previous_claim)}.",
            ]
        lines += [
            "",
            "LAGLIGA PÅSTÅENDEN",
            self._legal_claims_listed(shown, legal),
            "",
            "Du får säga sanningen, ett högre (en bluff) eller ett lägre. Tänk på vad "
            "du tjänar på: ett påstående under dina tärningar kan ingen syna utan att "
            "förlora, ett påstående över är en bluff.",
            "",
            "Svara med JSON:",
            '{"claim": <heltal ur listan ovan>, "reasoning": "<kort motivering>"}',
        ]
        return "\n".join(lines)

    def _legal_claims_listed(self, shown: int, legal: list[int]) -> str:
        """Lista de lagliga påståendena med riktning mot tärningarna.

        Modellen kan Meiers ordning sämre än koden. Utan riktningen händer det att
        den kallar ett högre påstående för "lägre" i motiveringen. Märkningen gör
        att motiveringen och draget inte kan peka åt olika håll.
        """
        marked = []
        for v in legal:
            if v == shown:
                tag = "exakt dina tärningar"
            elif rules.is_higher(v, shown):
                tag = "högre, alltså bluff"
            else:
                tag = "lägre, alltså sant men svagare"
            marked.append(f"{rules.name(v)} ({tag})")
        return "; ".join(marked)

    # -- Beslut 2: slå (spelaren ser tärningarna, om den inte väljer bort det) --
    def announce_shake(
        self, dice: tuple[int, int], *, previous_claim: int, opponent: str | None = None
    ) -> Announcement:
        """Spelaren slår: skakar bägaren på nytt och måste säga ett högre påstående.

        Reglerna låter spelaren lyfta på locket på sitt eget slag, och det är det
        normala. Spelaren väljer först om den vill titta, och sedan vad den säger.
        Avstår den från att titta går påståendet genom :meth:`announce_unseen`, som
        inte känner till tärningarna.
        """
        if self.llm is None:
            choice = self.policy.decide_shake(previous_claim)
            seen, reason = choice.action != "unseen", choice.reason
        else:
            seen, reason = self._ask(
                self._shake_context(previous_claim, opponent),
                self._parse_seen,
                decision="titta eller inte",
            )

        ann = (
            self.announce(dice, previous_claim=previous_claim, opponent=opponent)
            if seen
            else self.announce_unseen(dice, previous_claim=previous_claim, opponent=opponent)
        )
        return replace(
            ann,
            choice_line="Jag tittar på tärningarna." if seen else "Jag påstår utan att titta.",
            choice_reasoning=reason,
        )

    @staticmethod
    def _parse_seen(data: dict) -> tuple[bool | None, str]:
        """Tolkar valet att titta (``seen``) eller avstå (``unseen``)."""
        reason = str(data.get("reasoning") or "").strip()
        value = data.get("seen")
        if isinstance(value, bool):
            return value, reason
        if isinstance(value, str):
            v = value.strip().lower()
            if v in ("true", "ja", "j", "titta", "tittar"):
                return True, reason
            if v in ("false", "nej", "n", "unseen", "utan att titta"):
                return False, reason
        return None, reason

    def _shake_context(self, previous_claim: int, opponent: str | None) -> str:
        higher = legality.unseen_claims(previous_claim=previous_claim)
        return "\n".join(
            [
                "SLAG – TITTA ELLER INTE TITTA",
                f"Du skakar bägaren på nytt och måste säga ett strikt högre påstående "
                f"än {rules.name(previous_claim)}.",
                "Du får lyfta på locket och titta på tärningarna innan du påstår. "
                "Det är det vanliga.",
                self._opponent_note(opponent),
                "",
                f"Det finns {len(higher)} lagliga påståenden över {rules.name(previous_claim)}: "
                f"{', '.join(rules.name(v) for v in higher)}. Du behöver alltså inte Meier, "
                "och du behöver inte dina egna tärningar, för att kunna säga något lagligt. "
                "Att titta är ett val om information, inte ett krav.",
                "",
                "Att titta ger dig något att luta påståendet mot. Att avstå döljer "
                "informationen för bordet, men du vet då inte vad du säger. En syn går "
                "ändå hem om tärningarna visar påståendet eller högre.",
                "",
                "Svara med JSON:",
                '{"seen": true | false, "reasoning": "<kort motivering>"}',
            ]
        )

    def announce_unseen(
        self, dice: tuple[int, int], *, previous_claim: int, opponent: str | None = None
    ) -> Announcement:
        """Fintaktikens väg: spelaren har valt bort titten och påstår högre utan att ha tittat."""
        if not rules.is_valid_value(previous_claim):
            raise ValueError(f"{previous_claim} är inte ett giltigt påstående")
        legal = legality.unseen_claims(previous_claim=previous_claim)
        if not legal:
            raise ValueError(
                f"Kan inte slå: {rules.name(previous_claim)} är högst, det finns inget högre påstående"
            )
        shown = rules.read_dice(*dice)
        context = self._unseen_context(previous_claim, legal, opponent)
        if self.llm is None:
            decision = self.policy.decide_raise(previous_claim)
            claim = decision.claim if decision.claim in legal else legal[-1]
            reason = decision.reason
        else:
            claim, reason = self._ask(
                context,
                lambda d: self._parse_claim(d, legal),
                decision="påstående utan att titta",
            )

        return Announcement(
            dice=(dice[0], dice[1]),
            shown=shown,
            claim=claim,
            truth=rules.is_true_claim(claim, shown),
            line=self._say(claim),
            reasoning=reason,
            role=self.role.key,
            proposed=claim,
            unseen=True,
        )

    def _unseen_context(
        self, previous_claim: int, legal: list[int], opponent: str | None
    ) -> str:
        return "\n".join(
            [
                "SLAG UTAN ATT TITTA",
                "Du har valt att inte lyfta på locket. Du ser inte tärningarna.",
                f"Du måste säga ett strikt högre påstående än {rules.name(previous_claim)}.",
                self._opponent_note(opponent),
                "",
                "LAGLIGA PÅSTÅENDEN",
                ", ".join(rules.name(v) for v in legal),
                "",
                "Ett lågt påstående är lätt för nästa spelare att slå över, men svårt "
                "att få synat. Ett högt påstående sätter press och är svårare att slå "
                "över, men synas oftare.",
                "",
                "Svara med JSON:",
                '{"claim": <heltal ur listan ovan>, "reasoning": "<kort motivering>"}',
            ]
        )

    # -- Beslut 3: titta eller påstå utan att titta vid ett fullt varv -------------
    def announce_full_lap(
        self, dice: tuple[int, int], *, previous_claim: int, opponent: str | None = None
    ) -> Announcement:
        """Bägaren har gått ett helt varv: titta på de nya tärningarna eller påstå utan att titta?"""
        if not rules.is_valid_value(previous_claim):
            raise ValueError(f"{previous_claim} är inte ett giltigt påstående")
        choices = legality.full_lap_choices(previous_claim=previous_claim)
        if not choices:
            # Påståendet är Meier. Motorn slår om och börjar en ny omgång i stället.
            raise ValueError(
                f"Kan inte höja: {rules.name(previous_claim)} är högst, det finns inget högre påstående"
            )
        context = self._full_lap_context(previous_claim, choices, opponent)
        if self.llm is None:
            choice = self.policy.decide_full_lap(previous_claim)
            unseen, reason = choice.action == "unseen", choice.reason
        else:
            unseen, reason = self._ask(
                context,
                self._parse_full_lap,
                decision="titta eller inte vid ett fullt varv",
            )

        if unseen:
            ann = self.announce_unseen(dice, previous_claim=previous_claim, opponent=opponent)
        else:
            ann = self.announce(dice, previous_claim=previous_claim, opponent=opponent)
        return replace(
            ann,
            choice_line="Jag påstår utan att titta." if unseen else "Jag tittar på tärningarna.",
            choice_reasoning=reason,
        )

    def choose_at_lap_end(
        self,
        claim: int,
        *,
        lives: int = 3,
        knows_false: bool | None = None,
        opponent: str | None = None,
    ) -> ActionDecision:
        """Bägaren har gått ett helt varv tillbaka: syna eller höja?

        ``knows_false`` är spelarens egen kunskap om sitt påstående, och den är
        privat: den som satte påståendet vet om det var sant, utom när det lades
        utan att titta. Vid Meier finns inget att höja, och då är ``slå`` ett
        omslag som börjar en ny omgång.
        """
        if not rules.is_valid_value(claim):
            raise ValueError(f"{claim} är inte ett giltigt påstående")
        choices = legality.lap_end_choices(claim=claim)
        if self.llm is None:
            decision = self.policy.decide_lap_end(
                claim, lives=lives, knows_false=knows_false
            )
            action, reason = decision.action, decision.reason
            belief = decision.belief
        else:
            context = self._lap_end_context(claim, lives, choices, opponent, knows_false)
            action, reason = self._ask(
                context,
                lambda d: self._parse_response(d, choices),
                decision="syna eller höja vid ett helt varv",
            )
            belief = None
        if action not in choices:
            action = "slå"
        return ActionDecision(
            action=action,
            claim=None,
            line=self._lap_end_line(action, claim),
            reasoning=reason,
            role=self.role.key,
            belief=belief,
        )

    @staticmethod
    def _lap_end_line(action: str, claim: int) -> str:
        if action == "syna":
            return f"Jag synar {rules.name(claim)}."
        if rules.is_meier(claim):
            return "Jag slår om."
        return f"Jag höjer över {rules.name(claim)}."

    def _lap_end_context(
        self,
        claim: int,
        lives: int,
        choices: list[str],
        opponent: str | None,
        knows_false: bool | None,
    ) -> str:
        delar = [
            "SYNA ELLER HÖJA",
            f"Bägaren har gått ett helt varv och är tillbaka hos dig. Du satte "
            f"påståendet {rules.name(claim)}, och du får inte skicka vidare.",
            f"Du har {lives} liv kvar.",
        ]
        if knows_false is True:
            delar.append(
                "Du tittade när du satte påståendet, så du vet att det är falskt."
            )
        elif knows_false is False:
            delar.append(
                "Du tittade när du satte påståendet, så du vet att det är sant."
            )
        else:
            delar.append(
                "Du lade påståendet utan att titta, så du vet inte om det är sant."
            )
        if opponent:
            delar.append(self._opponent_note(opponent))
        höja = (
            "tärningarna slås om och du börjar en ny omgång, utan livsförlust"
            if rules.is_meier(claim)
            else "tärningarna slås om och du måste säga ett högre påstående"
        )
        delar += [
            "",
            f"- Syna: lyft locket. Är påståendet falskt förlorar den som bär det "
            f"livet, och efter ett helt varv är det den som skickade vidare sist. "
            f"Är påståendet sant förlorar du livet. Meier kostar dubbelt.",
            f"- Slå: {höja}.",
            "",
            f"LAGLIGA VAL: {', '.join(choices)}",
            "",
            "Svara med JSON:",
            '{"action": "syna" | "slå", "reasoning": "<kort motivering>"}',
        ]
        return "\n".join(delar)

    @staticmethod
    def _parse_full_lap(data: dict) -> tuple[bool | None, str]:
        reason = str(data.get("reasoning") or "").strip()
        value = data.get("unseen")
        if isinstance(value, bool):
            return value, reason
        if isinstance(value, str):
            v = value.strip().lower()
            if v in ("true", "ja", "j", "utan att titta", "tittar inte"):
                return True, reason
            if v in ("false", "nej", "n", "titta", "tittar"):
                return False, reason
        return None, 'Du måste svara med "unseen": true eller false.'

    def _full_lap_context(
        self, previous_claim: int, choices: list[str], opponent: str | None
    ) -> str:
        return "\n".join(
            [
                "TITTA ELLER INTE TITTA",
                f"Bägaren har gått ett helt varv och är tillbaka hos dig. Du måste höja "
                f"över {rules.name(previous_claim)}.",
                "Tärningarna har slagits om och ligger under locket.",
                self._opponent_note(opponent),
                "",
                f"LAGLIGA VAL: {', '.join(choices)}",
                "- titta: lyft locket och säg ett påstående som du ser tärningarna.",
                "- utan att titta: påstå utan att lyfta på locket, som när man slår.",
                "",
                "Svara med JSON:",
                '{"unseen": true | false, "reasoning": "<kort motivering>"}',
            ]
        )

    # -- Beslut 4: syna, skicka vidare eller slå --------------------------
    def decide(
        self,
        claim: int,
        *,
        lives: int = 3,
        opponent: str | None = None,
        situation: str | None = None,
        kliv: int | None = None,
        svar_kvar: int | None = None,
        tittade: bool = False,
    ) -> ActionDecision:
        """Svara på ett påstående. Spelaren ser inte sina egna tärningar här.

        ``situation`` säger hur påståendet restes, och vid öppningen ändrar det
        bilden: se :meth:`meier.policy.BasePolicy.belief`. ``kliv`` är hur många
        steg över det förra påståendet det ligger. Alla påståenden är offentliga,
        så spelaren får veta det.

        ``svar_kvar`` och ``tittade`` är platsen: hur många som kan svara innan
        bägaren går tillbaka, och om den som satte påståendet tittade. Båda syns
        vid bordet, så modellen får dem i klartext.
        """
        if not rules.is_valid_value(claim):
            raise ValueError(f"{claim} är inte ett giltigt påstående")
        choices = legality.response_actions(claim=claim)
        context = self._response_context(
            claim, lives, choices, opponent, situation, kliv, svar_kvar, tittade
        )
        if self.llm is None:
            decision = self.policy.decide_response(
                claim,
                lives=lives,
                opponent_q=self._opponent_prior(claim, opponent),
                situation=situation,
                kliv=kliv,
                svar_kvar=svar_kvar,
                tittade=tittade,
            )
            action, reason = decision.action, decision.reason
            options = list(decision.options)
            belief = decision.belief
            if action not in choices:
                # Policyn kan vilja slå mot Meier. Det går inte, så ta det bästa
                # av de val som återstår i stället för att kasta.
                action = "skicka"
        else:
            action, reason = self._ask(
                context,
                lambda d: self._parse_response(d, choices),
                decision="svar på påstående",
            )
            options, belief = [], None

        return ActionDecision(
            action=action,
            claim=None,
            line=self._say_action(action, claim),
            reasoning=reason,
            role=self.role.key,
            options=options,
            belief=belief,
        )

    def _say_action(self, action: str, claim: int) -> str:
        """Repliken som hör till svaret på ett påstående — inte till ett eget påstående.

        Byggs ur draget, av samma skäl som :meth:`_say`.
        """
        fallbacks = {
            "syna": f"Jag synar {rules.name(claim)}.",
            "skicka": f"Jag skickar vidare {rules.name(claim)}.",
            "slå": f"Jag slår och påstår högre än {rules.name(claim)}.",
        }
        return fallbacks.get(action, f"Jag säger {rules.name(claim)}.")

    @staticmethod
    def _parse_response(data: dict, choices: list[str]) -> tuple[str | None, str]:
        value = data.get("action")
        if not isinstance(value, str):
            return None, 'Du måste svara med "action".'
        v = value.strip().lower().rstrip("!.")
        aliases = {
            "slå": "slå", "sla": "slå", "höj": "slå", "hoj": "slå", "raise": "slå",
            "syna": "syna", "syn": "syna", "call": "syna", "se": "syna",
            "skicka": "skicka", "skicka vidare": "skicka", "vidare": "skicka",
            "pass": "skicka", "skickar": "skicka",
        }
        action = aliases.get(v)
        if action is None or action not in choices:
            return None, f'"{value}" är inte ett av valen: {", ".join(choices)}.'
        return action, str(data.get("reasoning") or "").strip()

    def _response_context(
        self,
        claim: int,
        lives: int,
        choices: list[str],
        opponent: str | None,
        situation: str | None = None,
        kliv: int | None = None,
        svar_kvar: int | None = None,
        tittade: bool = False,
    ) -> str:
        delar = [
            "SITUATIONEN",
            f"Bägaren är hos {opponent or 'motståndaren'}, som säger {rules.name(claim)}.",
            f"Du har {lives} liv kvar.",
            self._opponent_note(opponent),
        ]
        plats = self._plats_note(svar_kvar, tittade)
        if plats:
            delar.append(plats)
        if kliv is not None:
            delar.append(f"Påståendet ligger {kliv} kliv över det som stod innan.")
        hur = self._situation_note(opponent, situation)
        if hur:
            delar.append(hur)
        bord = self._table_note()
        if bord:
            delar += ["", bord]
        delar += [
            "",
            self._odds_note(claim),
            "",
            f"LAGLIGA VAL: {', '.join(choices)}",
            "- slå: skaka bägaren utan att titta och säga ett strikt högre påstående.",
            "- syna: lyft locket. Visar tärningarna lägre än påståendet förlorar "
            "den som påstod ett liv, annars förlorar du ett. Meier kostar två.",
            "- skicka: skicka bägaren vidare med samma påstående och ta över ansvaret för det.",
            "",
            "Svara med JSON:",
            '{"action": "slå" | "syna" | "skicka", "reasoning": "<kort motivering>"}',
        ]
        return "\n".join(delar)

    @staticmethod
    def _plats_note(svar_kvar: int | None, tittade: bool) -> str:
        """Platsen i ord: hur många som kan svara, och om nästa vet något.

        Bara det bordet visar. Ingen rekommendation — vad platsen är värd avgör
        spelaren.
        """
        if svar_kvar is None or svar_kvar < 1:
            return ""
        if svar_kvar == 1:
            rad = (
                "Du sitter sist: skickar du vidare fullbordas varvet och bägaren "
                "går tillbaka till den som satte påståendet."
            )
        else:
            rad = (
                f"Det är {svar_kvar} spelare kvar innan bägaren går tillbaka till "
                "den som satte påståendet."
            )
        if tittade:
            return rad + " Den spelaren har tittat och vet om påståendet håller."
        return rad + " Den spelaren tittade inte och vet inte om påståendet håller."

    # -- Repliken ----------------------------------------------------------
    @staticmethod
    def _say(claim: int) -> str:
        """Repliken som hör till ett påstående.

        Den byggs ur draget, inte ur ett eget modellanrop. Repliken är kosmetisk
        och styrs inte av spelarens parametrar, så ett extra anrop per drag vore
        bara kostnad utan inverkan på spelet. Det som styr hur spelaren *spelar*
        är motiveringen och påståendet, och de kommer från beslutsanropet.
        """
        return f"Jag säger {rules.name(claim)}."
