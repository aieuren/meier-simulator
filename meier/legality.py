"""Vad som är lagligt i ett givet spelläge — och inget mer.

Det här lagret äger **reglerna**. Det svarar på frågan "vilka drag får spelaren
göra just nu?" och aldrig på "vilket drag är bäst?". Den frågan hör till
spelaren (LLM:en), inte till koden.

Uppdelningen är avsiktlig. En tidigare version lade strategin i koden och
lämnade bara repliken åt modellen. Det gjorde varje spelare till samma formel
med olika konstanter. Här är koden i stället domare: den räknar upp de lagliga
dragen och avvisar allt annat, så att en LLM kan spela fritt utan att kunna
bryta spelets regler.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import rules

#: De tre svar en spelare kan ge på ett påstående, i den ordning reglerna listar dem.
RESPONSES: tuple[str, ...] = ("syna", "slå", "skicka")

#: De två valen vid ett fullt varv (bägaren har gått ett helt varv).
FORCED_CHOICES: tuple[str, ...] = ("titta", "unseen")

#: De två valen när bägaren gått ett helt varv tillbaka till den som satte
#: påståendet. Den får inte skicka vidare. ``slå`` täcker både att höja och,
#: vid Meier, att slå om och börja en ny omgång.
LAP_END_ACTIONS: tuple[str, ...] = ("syna", "slå")


def response_actions(*, claim: int) -> list[str]:
    """Vilka svar som är lagliga på påståendet ``claim``.

    ``syna`` och ``skicka`` är alltid lagliga. ``slå`` kräver att det finns ett
    högre påstående att säga, så mot Meier — som är högst — faller det bort. Att erbjuda
    ett slag utan högre påstående vore att erbjuda ett drag som inte går att utföra.
    """
    if not rules.is_valid_value(claim):
        raise ValueError(f"{claim} är inte ett giltigt påstående")
    if rules.higher_options(claim):
        return list(RESPONSES)
    return [a for a in RESPONSES if a != "slå"]


def legal_claims(*, shown: int, previous_claim: int | None = None) -> list[int]:
    """Alla påståenden spelaren får säga, givet vad tärningarna visar.

    ``shown`` är det spelaren ser i bägaren. ``previous_claim`` är påståendet som ligger
    (``None`` vid omgångens första påstående). Regeln är att påståendet måste vara **strikt
    högre** än det som ligger, och att det alltid måste vara ett giltigt utfall.

    Vid första påståendet finns ingen undre gräns utöver utfallen själva, så hela
    rangordningen är laglig — även ``31``, det lägsta. Det är därför en spelare
    kan påstå under sina egna tärningar.
    """
    if not rules.is_valid_value(shown):
        raise ValueError(f"{shown} är inte ett giltigt utfall")
    if previous_claim is None:
        return list(rules.RANKING)
    if not rules.is_valid_value(previous_claim):
        raise ValueError(f"{previous_claim} är inte ett giltigt påstående")
    return rules.higher_options(previous_claim)


def unseen_claims(*, previous_claim: int) -> list[int]:
    """Påståenden som är lagliga när spelaren slår utan att titta.

    Samma krav som annars: strikt högre än påståendet som ligger. Att spelaren inte
    ser tärningarna ändrar inte vad som är lagligt, bara vad som är klokt.
    """
    if not rules.is_valid_value(previous_claim):
        raise ValueError(f"{previous_claim} är inte ett giltigt påstående")
    return rules.higher_options(previous_claim)


def full_lap_choices(*, previous_claim: int) -> list[str]:
    """Vilka val som är lagliga när den som satte påståendet ska höja.

    Bägaren har gått ett helt varv tillbaka till den som påstod. Väljer spelaren
    att höja finns ett högre påstående att säga, och då väljer spelaren att titta
    på de nya tärningarna eller att påstå utan att titta. Är påståendet redan
    Meier finns inget högre: då är höjningen ett omslag som börjar en ny omgång,
    och valet faller bort.
    """
    if not rules.is_valid_value(previous_claim):
        raise ValueError(f"{previous_claim} är inte ett giltigt påstående")
    if not rules.higher_options(previous_claim):
        return []
    return list(FORCED_CHOICES)


def lap_end_choices(*, claim: int) -> list[str]:
    """Vilka val som är lagliga när bägaren gått ett helt varv tillbaka.

    Den som satte påståendet får inte skicka vidare. Den måste syna eller höja,
    och vid Meier är höjningen ett omslag som börjar en ny omgång.
    """
    if not rules.is_valid_value(claim):
        raise ValueError(f"{claim} är inte ett giltigt påstående")
    return list(LAP_END_ACTIONS)


def is_legal_claim(claim: int, *, previous_claim: int | None = None) -> bool:
    """Är ``claim`` ett lagligt påstående att säga?"""
    if not rules.is_valid_value(claim):
        return False
    if previous_claim is None:
        return True
    if not rules.is_valid_value(previous_claim):
        return False
    return rules.is_higher(claim, previous_claim)


def is_legal_response(action: str, *, claim: int) -> bool:
    """Är ``action`` ett lagligt svar på påståendet ``claim``?"""
    if not rules.is_valid_value(claim):
        return False
    return action in RESPONSES


def is_legal_full_lap(choice: str, *, previous_claim: int) -> bool:
    """Är ``choice`` lagligt vid ett fullt varv över ``previous_claim``?"""
    return choice in full_lap_choices(previous_claim=previous_claim)


@dataclass(frozen=True)
class Violation:
    """Ett avvisat drag: vad spelaren ville göra och varför det inte gick."""

    action: str
    reason: str
