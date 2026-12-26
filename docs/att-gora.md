# Att göra

Saker att titta på, och saker vi bestämt. Att en punkt står här betyder inte att
vi bestämt att ändra något: bara avsnittet **Beslutat, inte byggt** är beslut,
och inget under **Inte nu** är infört.

Bakåtkompatibilitet behövs inte. Loggarna kan slängas och matcherna köras om, så
ett ändrat loggformat är fritt fram.

Förslag vi vill titta på men inte bestämt står under **Förslag att titta på**.
De längre utredningarna, med uträkningar och krav, står i
[forslag-att-bygga.md](forslag-att-bygga.md).

Ordlistan är satt: skickat vidare och fullt varv, omgång betyder spel fram till
en syn eller ett Meier-varv, bluff i stället för lögn, och bordet i stället för
population eller global. Utgångsvärdet är det valda talet, bordets nivå är vad
bordet visat, och bordets summa är antalet gånger något hänt. En profil är
parametrarna plus en speltaktik, och orden för en spelares inre är bortlagda
till förmån för profil.

## Klart

- **Talen styr spelet.** `taktiker/default.yaml` äger talen och taktikreglerna;
  `profiler/<nyckel>.yaml` äger namn, beskrivning, parametrar och taktikval.
  `meier/taktik.py` läser och prövar filerna, `roster.py` bygger registret ur
  dem. Ett test kör filens tal mot dagens konstanter och kräver beslut för beslut
  samma svar.

Punkterna som stod här är införda. De står kvar som en kort minneslista över
vad som beslutades, inte som arbete som återstår.

- **Trolig höjning.** En tvingad bluff läggs som taktiken säger: som minsta
  klivet, den billigaste lögnen, eller dragen ur tärningarnas egen fördelning, så
  att den inte går att skilja från en ärlig höjning på klivet. Valet är flaggan
  `bluffkliv` i taktikfilen, inte ett tal i profilen. Samma flagga styr slaget
  utan titt. Meier är inget undantag. Se `docs/agent-model.md`, avsnittet om
  trolig höjning.
- **Klivet når den som svarar.** Motorn skickar höjningens storlek till den som
  ska svara, tillsammans med påståendet och livläget. Fyra tal i taktiken styr
  hur tungt klivet väger, och alla står på noll, så beteendet är oförändrat tills
  de sätts.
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

## Beslutat, inte byggt

- **Profil = parametrar + speltaktik.** Profilen gäller hela matchen och hela
  serien. Ett byte av parametrar eller speltaktik är en konfiguration mellan
  serier, aldrig under en match eller en pågående serie.
- **Speltaktiken gäller båda motorerna.** Regelspelaren räknar draget ur mallen;
  LLM-spelaren får samma mall som ram för vilka drag som bjuds, och svaret prövas
  mot samma gräns.
- **Ingen seedning.** Vi kör inte om enskilda matcher; underlaget är serien och
  statistiken över tid. Ingen `--seed`, inget seed-fält i protokollet.
- **Två taktiker till, när `default` sitter.** `troskel` (syna när tron går över
  tröskeln) och `min_hojning` (höjer alltid minsta lagliga). Med dem behövs en
  andra formel, och först då är det värt att bygga ett uttrycksspråk i filen.
- **Spelrum per serie.** `ingen`, `visa` och `följ`, se `agent-model.md` 9.2.
  `ingen` är dagens beteende, så inget ändras förrän läget slås på.
- **Promptarna blir filer** med en delad regeltext som ett test vaktar mot
  `legality.py`, och `{spelstil}` renderat ur parametrarna.
- **Ta bort den döda syn-grenen** i `BasePolicy.decide_full_lap`. Vid ett fullt
  varv med Meier frågas spelaren aldrig: `announce_full_lap` kastar fel innan
  policyn anropas, och `Session._after_claim` loggar ett Meier-varv och slår om.
  Raden `Decision("syna", ...)` kan alltså aldrig nås. Den ska bort innan
  taktiken blir en fil, så att ingen död gren flyttar in i en mall.

## Förslag att titta på

Punkter vi kan titta på. Att de står här är ingen ändring vi bestämt, och ingen
av dem är byggd.

- **Förutseende ska gälla även slå.** I dag räknar bara skicka vidare med vilka
  som sitter efter. Den som slår får också spelare efter sig som kan syna, men
  det syns inte i värdet av att slå. Så fort förutseende är över 0 slår spelaren
  därför för ofta. Låt båda svaren räkna med platsen. Tills det är byggt bör
  förutseende stå på 0.

## Inte nu

Punkter som vi medvetet skjuter upp.

Ordningen i historiken. Bedömaren ser summor, inte i vilken ordning sakerna
hände, så en motståndare som bluffade tidigt och skärpte sig sent ser likadan ut
som en som gjorde tvärtom.

Sedan `minne` finns går det att korta minnet — bilden kan byggas på de senaste
avslöjandena i stället för hela serien — men det är ett **fönster**, inte en
ordning: inom fönstret väger allt fortfarande lika. Att väga in *ändrat* beteende,
alltså att en spelare skärpte sig efter att ha blivit tagen, kräver att sakerna
vägs efter när de hände. Det är fortfarande för svårt.

**Motståndarens liv väger alltid lika mycket.** `annans_liv_vikt` är ett fast tal
per taktik, men det rätta talet beror på bordet. En rimlig bild är min andel av
bordets återstående liv, alltså `mina liv / motståndarnas liv`: 0,33 vid fyra
spelare med fulla liv, 0,50 vid tre och 1,00 i duellen, där hans förlust och min
vinst är samma sak. Standardens 0,5 är trespelarbordets tal. Att bygga det kräver
att motorn skickar motståndarnas liv till policyn, och varje väntevärde i spelet
ändras, så serier före och efter går inte att jämföra. Samma lucka syns i
`l_lose`: formeln vet inte att ett liv kan vara det sista, så en syn som
eliminerar kostar lika mycket som en som sårar.
