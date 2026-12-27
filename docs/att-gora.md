# Att göra

Saker att titta på, och saker vi bestämt. Att en punkt står här betyder inte att
vi bestämt att ändra något. Besluten står under **Klart**, **Byggt, med
anteckning** och **Beslutat, inte byggt**; resten är kandidater, och inget under
**Inte nu** är infört.

Bakåtkompatibilitet behövs inte. Loggarna kan slängas och matcherna köras om, så
ett ändrat loggformat är fritt fram.

Så underhålls listan:

- En punkt per rad, numrerad i den ordning den kom in. Numren flyttas aldrig, för
  då tappar trådarna varandra.
- Varje punkt säger **vad den kräver**, inte bara vad den vill: ett tal, en flagga
  eller en ny mekanik.
- Lägg till när vi kommer på något. Stryk inget; skriv i stället vad som hände.
- Punkter som redan är byggda eller medvetet uppskjutna står kvar med sin status,
  så att de inte föreslås igen.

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

## Byggt, med anteckning

### Punkt 14: byggd 2026-11-28, när platsen kom in

`_hold_value` prisade varje pass med bordets synchans, som om bägaren alltid gick
till en spelare utan kunskap. Nu räknas platsen: `svar kvar i varvet` säger hur
många som kan syna innan bägaren går tillbaka, och `den som satte påståendet
tittade` säger om den spelaren vet. Tittade hen testas ett falskt påstående alltid
och ett sant aldrig, så ett pass från sista platsen är ett vad.

Att titta syns vid bordet — bägaren lyfts — så uppgiften är offentlig och får stå
i underlaget. Det som fortfarande saknas är höjningens egen plats: den som slår
blir själv den som sätter påståendet, och hur många som då kan svara efter hen
räknas fortfarande med bordets medelvärde.

### Punkt 11: byggd 2026-12-21, när regeln ändrades

Punkten stod länge som "inte en syn", och skälet var regeltexten. Den gamla
PDF:en sa att den som får bägaren tillbaka **måste höja**. Fick den som bluffat
syna efter ett helt varv skulle bluffen bli gratis: ljug, låt varvet gå, syna,
och ta ett liv av den som skickade vidare sist.

Den nya PDF:en (hämtad 2026-12-21) säger något annat. Spelaren får **inte skicka
vidare** utan måste **syna eller höja**, och vid Meier **syna eller slå om**.
Reglerna har alltså själva valt att göra "skicka vidare" till en riktig insats.
Maskinen följer dem.

Så här blev det:

- `Session.claimer_knows` minns om den som satte påståendet tittade. Bara den
  spelaren får veta om påståendet var sant, och bara vid ett helt varv.
- `Session._resolve_lap_end` ger valet. Synar spelaren fälls påståendet som en
  vanlig syn, och `holder` — den som skickade vidare sist — betalar.
- `BasePolicy.decide_lap_end` värderar valet med samma formel som `decide_call`,
  men formeln vet inte om det egna påståendet är sant: den räknar med tärningarnas
  bild, som alla andra gånger.
- Fakta om det egna påståendet finns i taktikreglernas underlag
  (`jag sade påståendet`, `påståendet är falskt`, `påståendet är sant`), så
  taktiken äger frågan. Varje taktik skriver båda riktningarna: syna det falska,
  slå det sanna.

Kvar som egen punkt: kunskapen når inte valet att titta eller inte titta
(punkt 15).

### Punkt 21: byggd 2026-11-26, när statistiktilltron vände

`_statistics_trust_words` och `profile_text` säger nu "litar på bordet" i den
låga ändan och "räknar hårt på tärningarna" i den höga. Axeln är tärningarna mot
bordet, inte förnuft mot känsla. LLM-prompten följer med, så en spelare med låg
tilltro får höra att hen ska gå på vad bordet visat i stället för på magkänsla.

På samma gång rättades avsnitt 6.04 i `agent-model.md`. Det påstod fortfarande
att gissningen mätte `1 − synfrekvens/tärningarnas` och att den låg 0,1 för högt;
båda var fel efter vändningen. De två mätta intervallen som stod där gällde den
gamla riktningen och är borttagna; serierna får mätas igen.

### Punkt 22: byggd 2026-11-26

`styrfiler.md` §7 säger "Fem av de fjorton profilerna" och namnger ordningen på
tuplarna. Talen stämde; antalet gjorde det inte. De nio övriga hänvisas till
`profiler/`.

### Punkt 24: byggd 2026-11-26

`AgentParams` bär nu `förutseende` (0–1) och `minne` (antal avslöjade påståenden,
utelämnat = hela serien). Taktikfilen har tappat dem, och en taktikfil som
skriver in någon av dem avvisas som okänd nyckel. Profilfilen tar dem i
`profil:`-blocket, valfria.

`minne` är kvar som **antal** och inte som andel. En andel skulle kräva en
definition av andel av vad, och de två kandidaterna är sämre: andelen av bordets
tak på 400 avslöjanden gör en gräns för minnesbruket till en skala, och andelen
av serien gör fönstret längre ju längre serien blir, alltså en ny mekanik.
Antalet gör dessutom flytten beteendebevarande: serier före och efter går att
jämföra, vilket de inte gör om fönstrets längd ändras.

`taktiker/färskt.yaml` är borta. Den var `oberäknelig` med ett minne, och när
minnet flyttade till profilen fanns ingen skillnad kvar. David och Johan delar
nu `oberäknelig` och skiljs åt bara av profilens `minne`, alltså precis som
förut.

Ett ställe rör beteendet: LLM-prompten säger nu vad förmågorna betyder, men bara
när de inte är standard. Johan får en rad om sitt korta minne; alla andra får
samma prompt som förut.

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

Punkter vi kan bygga in, i den ordning de kom in. De flesta är inget vi
bestämt, och de står kvar med sin status även när de är byggda eller skjutna på,
så att de inte föreslås igen.

### Så läses listan

Spelarna har i dag ett rikt språk för vad de **tror** om de andra och ett fattigt
för vad de **gör**. Av taktikfilens tal beskriver de flesta en tro:
`synrisk_lägst` och `synrisk_högst` (hur ofta jag räknar med att bli synad),
`bluff_oppning` (hur ofta jag tror att en öppning är falsk) och klivtalen (hur
klivet flyttar min bild av påståendet). Bara två beskriver en handling:
`avstå_titt_andel` och `bluffkliv`. Minnet var den tredje, men det hör nu till
profilen som en förmåga; se punkt 24.

Därför känns många punkter nedan inte som vikter. Det finns tre sorter:

| Sort | Vad det är | Vad det kostar |
|---|---|---|
| **Tal** | En vikt eller tröskel som flyttar spelaren längs en axel den redan har | Litet. En rad i taktikfilen. |
| **Flagga** | Ett val mellan två kända vägar, som `bluffkliv` | Litet. En flagga och en gren i formeln. |
| **Skäl** | Ett drag vars värde ligger i vad det gör med nästa spelare eller med bilden av mig | Stort. Kräver att beslutet ser något utanför spelarens egen position. |

Ett skäl går inte att sätta som ett tal. Talet skulle bara säga *hur mycket* av
ett drag spelaren gör, inte *varför* den gör det. Att höja `oförutsägbarhet` gör
spelaren ojämnare, inte klokare.

### Tio saker en verklig spelare gör som Helge inte gör

Listan kom från en genomgång av vad som skiljer en människa vid bordet från
regelspelaren. Punkt 1–6 går att bygga in och mäta. Punkt 7–10 är svårare, och
punkt 9 kräver en kanal som simulatorn inte har.

| # | Punkten | Kräver | Läge i dag |
|---|---|---|---|
| 1 | **Räknar med sina liv.** Man spelar annorlunda med ett liv kvar än med tre. | Att formeln ser `liv` | Halvt. `liv` finns i underlaget för taktikregler, men `decide_call` tar emot det och räknar inte med det. En taktik kan redan skriva en regel på liv. |
| 2 | **Räknar med antalet spelare.** Två mot varandra är ett annat spel än fem runt bordet. | Bordets storlek i beslutet | Inget. `CALL_ODDS` beror bara på påståendet och `_p_called` är en fast kurva. Antalet syns i loggen men når aldrig formeln. |
| 3 | **Tänker på vem som sitter efter.** Man ger gärna ett svårt påstående till den som leder eller bara har ett liv kvar. | Nästa spelare och dennes liv | Inget, utom vid fullt varv: där skickas nästa spelares namn med till agenten, men formeln läser det inte. |
| 4 | **Bedömer klivet.** Den som måste slå 54 och säger 61 är misstänkt, medan 66 kan vara ärligt. | Tro som flyttas av klivet | Byggt men avstängt. `klivvikt` och de tre klivandelarna står på noll. Notera att det är trosidan, inte görsidan. |
| 5 | **Väljer höjningens storlek med flit.** Man hoppar högt för att pressa, eller lägger sig strax under ett jobbigt tal. | Ett val bland lagliga påståenden, med ett skäl | Inget. `decide_raise` tar minsta lagliga eller drar ur tärningarnas fördelning. |
| 6 | **Bluffar frivilligt, också nedåt.** Man ljuger i öppningen, eller säger mindre än man har för att lägga en fälla. | Att påståendet blir ett val | Omöjligt i dag. `claim = shown` när det är lagligt, så en öppning är alltid sann och ett påstående under tärningarna finns inte. `bluff_oppning` är en tro om andras öppningar, inte ett eget drag. |
| 7 | **Uppdaterar bilden av kompisarna under kvällen.** "Pelle har bluffat två gånger nu." | Fönster över de senaste avslöjandena | Byggt. `minne` i profilfilen sedan 2026-11-26, se `docs/agent-model.md`. |
| 8 | **Bygger ett rykte och använder det.** Man är ärlig länge och bluffar sedan när det verkligen gäller. | En bild av mig i de andras huvuden, och ett val som spenderar den | Inget. Bedömaren tittar bara utåt. |
| 9 | **Uppfattar kroppsspråk och prat.** Tvekan, tonläge, hur länge någon tittar under locket. | En kanal som inte finns | Omöjligt utan en påhittad signal. Simulatorn har ingen kropp. En sådan signal skulle vara en ny mekanik, inte en taktik. |
| 10 | **Har andra mål än att överleva.** Hämnd, att slå ut en viss kompis, eller en vild chans för att det är roligt. | Ett mål som inte är egna liv | Inget. Allt värderas i egna liv, och `annans_liv_vikt` är symmetrisk. Underlaget finns: sammanställningen vet redan vem som synat vem. |

### Fler förslag

| # | Förslaget | Kräver | Läge i dag |
|---|---|---|---|
| 11 | **Den som bär påståendet vet om det är sant när bärningen kommer tillbaka.** Går ett påstående ett helt varv utan syn får den som sa det bärningen tillbaka. Den vet då om påståendet var sant, och det vet ingen annan. | Att kunskapen når beslutet | **Byggd 2026-12-21**, när regeln ändrades: `_resolve_lap_end`, `claimer_knows` och `decide_lap_end`. Se avsnittet nedan. |
| 12 | **Bordets passivitet lärs inte in.** Att ett påstående gick ett helt varv utan syn är den starkaste signalen om hur passivt bordet är, och den når aldrig `_p_called`, som är en fast kurva. | Att sammanställningen räknar hur ofta bordet avstår | Inget. Hör till sammanställningen, inte till taktiken. |
| 13 | **Underspel.** Ett påstående under spelarens egna tärningar, sant men svagare än handen. | Samma som punkt 6 | Ordet finns i begreppslistan, men ingen taktik kan välja det. |
| 14 | **"Skicka vidare" är en insats, och ringens längd avgör vad den är värd.** Den som skickar vidare tar över ansvaret, och nästa spelare kan syna och få *den* att betala. Ju fler som sitter efter mig, desto större är risken att någon av dem synar. Sitter jag sist före den som satte påståendet är det **dyrast**, inte billigast: den som satte påståendet vet om det är sant och får syna (regel 2026-12-21), och då är det jag som betalar. | Att formeln vet hur många som sitter efter | Byggt 2026-11-28 (se nedan). `_p_testad` delar passet i två grenar, och platsen finns i underlaget som `svar kvar i varvet` och `den som satte påståendet tittade`. |
| 15 | **Kunskapen når inte valet att titta eller inte titta.** Den som vet att den bluffade har skäl att titta på de nya tärningarna: den måste veta vad den kan säga härnäst. Den som vet att påståendet var sant har skäl att höja utan att titta. | Att `decide_full_lap` får samma kunskap som `decide_lap_end` | Inget. Fakta om det egna påståendet finns i underlaget, men bara `decide_lap_end` läser dem. |
| 16 | **Förutseende ska gälla även slå.** I dag räknar bara skicka vidare med vilka som sitter efter. Den som slår får också spelare efter sig som kan syna, men det syns inte i värdet av att slå. Så fort förutseende är över 0 slår spelaren därför för ofta. | Att `slå` får platsen, alltså `svar_kvar` och `tittade`, som `skicka` redan får. Låt båda svaren räkna med platsen. | Inget. `decide_response` värderar `slå` med `_hold_value` utan platsen. Alla profiler har 0, så felet sover; tills det är byggt bör `förutseende` stå på 0. |
| 17 | **Försiktighet rör bara synen.** Talet sänker försprånget som en syn får (`inertia`), och når inget annat: inte `skicka`, inte `slå`, inte höjningens storlek och inte påståendet. En försiktig spelare synar mindre men bär, skickar och höjer som en orädd. | Att vi bestämmer om den ska gälla något mer än synen | Inget. `inertia()` läses i `decide_call`, `decide_response` och `decide_lap_end`, och ingen annanstans. Kommentaren i profilprovet i `styrfiler.md` säger "hur dyrt det känns att förlora ett liv", vilket låter bredare än det är. |
| 18 | **Får `taktikregler` hänvisa till `spelare_kvar` redan nu?** Eller ska det vänta tills fler än fem spelare kan mötas? | Ett beslut, ingen kod i dag | Inget. Ingen taktikregel använder `spelare_kvar`, och underlaget har det inte. |
| 19 | **Ska `spelregler:` vara en daterad etikett eller en hash av regeltexten?** En daterad etikett säger när texten lästes, en hash säger vilken text det var. | Ett beslut om vad etiketten ska betyda | Daterad etikett i alla åtta taktikfilerna (`meier-2026-12`). |
| 20 | **Statistiktilltro överlappar motståndarprofilering.** Båda talen styr hur mycket bilden av motståndaren väger mot tärningarna. | Talen får var sin uppgift: statistiktilltro väger tärningarna mot bordets erfarenhet, motståndarprofilering väger in den enskilda motståndaren ovanpå | Inget. `BasePolicy.belief` väger ihop allt med ett tal. |
| 21 | **Ordet för låg statistiktilltro säger känsla, inte bord.** Låg tilltro betyder numera att spelaren går på bordets bild, men bandet i `_statistics_trust_words` säger "spelar på känsla". Samma ord går in i LLM-prompten genom `profile_text`. | Att orden talar om bordet i stället för känslan, i både ordlistan och prompten | **Byggd 2026-11-26**: orden talar om bordet och tärningarna, i både ordlistan och prompten. Se ovan. |
| 22 | **`styrfiler.md` §7 säger "De fem profilerna i dag"** och listar fem tuplar. Registret har fjorton. | Att raden säger vad den menar, eller att listan fylls på ur registret | **Byggd 2026-11-26**: raden säger fem av fjorton och namnger ordningen på tuplarna. Se ovan. |
| 23 | **Låt flera spelare dela profil, som de redan kan dela speltaktik.** En spelare blir då ett namn som pekar på en profil och en speltaktik. Samma profil kan prövas med olika taktiker, och tvärtom. | Att de fyra talen får egna filer som spelarna pekar på, och att "profil" bara betyder de fyra talen, inte talen plus speltaktiken. Profilens namn ska inte skickas till LLM:en, så att den inte spelar en karikatyr | Inget. Varje spelare har sina egna fyra tal i sin fil, och `begrepp.md` räknar speltaktiken till profilen. |

| 24 | **Minne och förutseende hör till profilen, inte till speltaktiken.** Profilen är det som följer med personen även om hen byter sätt att spela, och speltaktiken är det man kan lära ut till någon annan. Att minnas bra och tänka ett steg längre är förmågor, alltså profil. | Att de två läses ur profilen i stället för taktikfilen, och ett beslut om minne ska fortsätta vara ett antal eller gå från 0 till 1 som de andra profilvärdena | **Byggd 2026-11-26**: båda läses ur `profil:`-blocket, och `minne` är kvar som antal. Se ovan. |
| 25 | **`spelaren.md` saknar ett lås mot formeln.** Filen har tio tabeller och ett antal trösklar, och ingen av dem räknas om av någon test. Grannfilerna är skyddade: `tests/test_docs.py` räknar om tabellerna i `om-meier-simulatorn.md` och `agent-model.md` ur `CALL_ODDS` och `BasePolicy`. | Att en test räknar om varje tabell i `spelaren.md` ur `Tal`, `AgentParams`, `CALL_ODDS` och `decide_response`, i samma form som `test_axel_section_tables_match_the_policy`. Alla går att räkna om: försiktighet 61/64, synförsprång 61/62/63, svaj 97/3/0 och 68/22/10, `annans_liv_vikt` 63/61, klivkurvan 65/56/47 % och bluffklivets fördelning 10/47/37/6 %. Samma test kan pröva att innehållsförteckningens länkar pekar på rubriker som finns. | Inget. Tabellerna stämmer med koden 2026-11-26 när de räknas om för hand, men inget larmar när de glider. |
| 26 | **Klivtalen räknas som antaganden i koden men som beteende i `spelaren.md`.** `kliv_ett`, `kliv_mellan` och `kliv_stort` ligger under `antaganden:` i filen, och `styrfiler.md` säger "kurvan är ett antagande om bordet, vikten ett beteende". `spelaren.md` kallar dem allihop beteende, och översikten räknar bara upp två antaganden. | Att översikten under Antaganden tar upp klivkurvan, och att avsnittet "Beteende-attribut: klivvikt, med kliv_ett, kliv_mellan och kliv_stort" delas så att kurvan står som antagande och `klivvikt` som beteende. | Inget. `ANTAGANDEN` i `meier/taktik.py` har de tre; översikten i `spelaren.md` beskriver 8 punkter för 11 tal och en flagga. |
| 27 | **Ett tal, tre namn.** `annans_liv_vikt` kallas "Värdet av andras liv" i `spelaren.md`, "Annans liv väger" i gränssnittet och vid sitt nyckelnamn i avsnittsrubriken. Den som läser texten och sedan öppnar taktikfliken hittar inte namnet. | Ett beslut om ordet — "Annans liv väger" (det gränssnittet visar) eller "Värdet av andras liv" — och samma ord i `spelaren.md`, `MENINGAR` i `meier/taktik.py` och `begrepp.md`. | Inget. "Värdet av andras liv" finns bara i `spelaren.md`; gränssnittet visar `rad.namn` ur `MENINGAR`. |
| 28 | **Ett liv är inte alltid −1.** Spelvärdet mäts i liv, och `spelaren.md` säger att ett eget liv är −1. Koden räknar med den förväntade livsförlusten, och `l_lose` ligger på 1,03–1,67 för vanliga påståenden eftersom Meier kan komma upp och kostar två liv. Dokumentets egen tabell visar `syna −1,02`, alltså mindre än ett liv. | Att Spelvärde-avsnittet säger att ett liv kostar två vid Meier och att tabellerna räknar med förväntad livsförlust — eller att texten håller sig till idealet och säger att den gör det. | Inget. `lives_lost` ger 2 när Meier är med på endera sidan, och `CALL_ODDS` viktar in det per påstående. |
| 29 | **"Varje gång" i Spelvärde-avsnittet är för brett.** Meningen säger att spelaren varje gång räknar ut ett spelvärde för varje val och tar det högsta. Tre undantag står i samma dokument: en taktikregel prövas före uträkningen, vid Meier finns bara två val, och en LLM-spelare räknar inget. | Att meningen säger "när ingen taktikregel gäller" och att den nämner att Meier har två val. | Inget. `decide_response` returnerar taktikregeln innan alternativen värderas, och `slå` finns inte när påståendet är Meier. |
| 30 | **"Svaj" är ett ord utan glosa.** `spelaren.md` och etiketten i taktikfliken ("Svaj i spelvärde") använder ordet, men `begrepp.md` har bara `Slump (jitter)`. | Ett beslut: antingen en glosrad för svajet — profilens oförutsägbarhet gånger taktikens `svaj_i_spelvärde` — eller att ordet byts ut i texten och i `MENINGAR`. | Inget. Namnet kommer ur `MENINGAR` i `meier/taktik.py`, och glosan finns inte. |
| 31 | **Två tabeller som är spegelbilder.** Avsnitten om motståndarprofilering och statistiktilltro säger att talen handlar om olika saker, men tabellerna ger samma trösklar när 0 byts mot 1: 63/63, 61/64 och 54/65. | Att texten säger att talen vrider samma axel tills punkt 20 är byggd, eller att tabellerna får olika svar när talen får var sin uppgift. | Inget. `belief` väger ihop dem, se punkt 20. |
| 32 | **Småfel i `spelaren.md` och `begrepp.md`.** "exvis" i exemplet under `annans_liv_vikt` (troligen "till exempel"), "Den har tre delar" som inte nämner fältet `beskrivning`, glosan Spelvärde som säger "per svar" fast Meier har två val och en taktikregel kan avgöra utan uträkning, rubriken "Taktikregler" som finns två gånger (den andra får ankaret `#taktikregler-1`), och ett mellanslag sist i "## Profilerna värden ". | En genomläsning av de tre ställena, med ett ordval som håller när punkt 29 är byggd. | Inget. Funna 2026-11-26 vid genomgången av filen. |
| 33 | **Profilen har "sex värden" i `spelaren.md` men "fyra tal och två förmågor" i resten.** `AgentParams`, `begrepp.md`, `styrfiler.md`, `om-meier-simulatorn.md` och README säger fyra tal mellan 0 och 1 plus två valfria förmågor, och `minne` anges i antal. Den nya inledningen räknar upp dem som sex värden och tappar att förmågorna följer med personen mellan speltaktiker — som är skälet till att de ligger i profilen (punkt 24). Samtidigt säger avsnittet om försiktighet att just den följer med vid taktikbyte, vilket nu låter som en skillnad utan grund. | Ett beslut om ordet: sex värden överallt, med `minne` som antal uttalat, eller "fyra tal och två förmågor" kvar — och att skälet till att förmågorna hör till profilen står kvar i texten. | Inget. `spelaren.md` säger sex värden i inledningen; `meier/policy.py` och fyra andra filer säger fyra tal och två förmågor. |

## Inte nu

Punkter som vi medvetet skjuter upp eller väljer bort.

Ordningen i historiken. Bedömaren ser summor, inte i vilken ordning sakerna
hände, så en motståndare som bluffade tidigt och skärpte sig sent ser likadan ut
som en som gjorde tvärtom.

Sedan `minne` finns går det att korta minnet — bilden kan byggas på de senaste
avslöjandena i stället för hela serien — men det är ett **fönster**, inte en
ordning: inom fönstret väger allt fortfarande lika. Att väga in *ändrat* beteende,
alltså att en spelare skärpte sig efter att ha blivit tagen, kräver att sakerna
vägs efter när de hände. Det är fortfarande för svårt.

Från [styrfiler.md](styrfiler.md), avsnitt 13:

- **Uttrycksspråk i filen.** Formler stannar i koden tills en andra formel
  behövs. Se [styrfiler.md](styrfiler.md) avsnitt 1.
- **`nära` som spelrum.** Taktikens rekommendation plus drag inom en marginal,
  uppskjutet tills `visa` och `följ` är mätta. Se [styrfiler.md](styrfiler.md)
  avsnitt 11.
- **Villkor på fler saker i taktikreglerna**: antal spelare kvar, och om den som
  satte påståendet tittade. Underlaget är förberett för dem, se
  [styrfiler.md](styrfiler.md) avsnitt 6.
- **Tabellvy ur filen.** Valt bort: den visar förstahandsvalet före slumpen,
  inte vad spelaren gör, och ledde till samma misstag som en gång gjorde att
  slå-värdet lästes fel.

**Motståndarens liv väger alltid lika mycket.** `annans_liv_vikt` är ett fast tal
per taktik, men det rätta talet beror på bordet. En rimlig bild är min andel av
bordets återstående liv, alltså `mina liv / motståndarnas liv`: 0,33 vid fyra
spelare med fulla liv, 0,50 vid tre och 1,00 i duellen, där hans förlust och min
vinst är samma sak. Standardens 0,5 är trespelarbordets tal. Att bygga det kräver
att motorn skickar motståndarnas liv till policyn, och varje väntevärde i spelet
ändras, så serier före och efter går inte att jämföra. Samma lucka syns i
`l_lose`: formeln vet inte att ett liv kan vara det sista, så en syn som
eliminerar kostar lika mycket som en som sårar.
