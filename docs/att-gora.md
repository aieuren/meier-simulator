# Att göra

Vad som återstår att göra, och vad som redan beslutats. Inget under "Inte nu"
är infört.

Bakåtkompatibilitet behövs inte. Loggarna kan slängas och matcherna köras om, så
ett ändrat loggformat är fritt fram.

Ordlistan är satt: skickat vidare och fullt varv, omgång betyder spel fram till
en syn eller ett Meier-varv, bluff i stället för lögn, och bordet i stället för
population eller global.
Utgångsvärdet är det valda talet, bordets nivå är vad bordet visat, och bordets
summa är antalet gånger något hänt.

## Klart

Punkterna som stod här är införda. De står kvar som en kort minneslista över
vad som beslutades, inte som arbete som återstår.

- **Minne per serie.** Motståndarbilden hör till bordet och följer med mellan
  matcherna när serien körs med minne. Jämförelser ska göras mellan serier,
  inte mellan enskilda matcher.
- **Två LLM-val per serie.** `decide_with_llm` och `read_with_llm` styr
  dragen och bedömningen för sig, och valet gäller en hel serie.
- **Omgången är enheten.** En omgång slutar med en syn, eller med att ett
  Meier-påstående gått ett helt varv utan syn (Meier-varv). Bara synen kostar
  liv, och matchens slut är ingen egen sort: den sista omgången slutar med syn.
- **När bedömningen görs.** Spelarna bedömer motståndarna en gång per match,
  när matchen är slut, och spelar matchen på bilden de hade med sig in. Ingen
  ombedömning efter ett påstående eller en omgång. Se `docs/agent-model.md`,
  avsnitt 6.02.

## Inte nu

Punkter som vi medvetet skjuter upp.

Ordningen i historiken. Bedömaren ser summor, inte i vilken ordning sakerna
hände, så en motståndare som bluffade tidigt och skärpte sig sent ser likadan ut
som en som gjorde tvärtom. Att väga in ändrat beteende över tid är för svårt
just nu.
