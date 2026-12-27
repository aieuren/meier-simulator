# Att göra

En idélista att jobba med: bara sådant vi skulle kunna göra.

Att en punkt står här betyder inte att den är bestämd. Är den inte införd är den
inte bestämd, och när den är införd försvinner den ur listan. Vad som är byggt
står i koden och i ändringsloggerna i [styrfiler.md](styrfiler.md) och
[agent-model.md](agent-model.md), och de stående besluten står i `AGENTS.md`.
Filen har därför inga statusar: ingen "klart", ingen "beslutat men inte byggt".

Bakåtkompatibilitet behövs inte. Loggarna kan slängas och matcherna köras om, så
ett ändrat loggformat är fritt fram.

Så underhålls listan:

- En punkt per rad, i den ordning den kom in.
- Varje punkt säger **vad den kräver**, inte bara vad den vill: ett tal, en flagga
  eller en ny mekanik.
- Lägg till när vi kommer på något, och stryk punkten när den är byggd.
- Numren löper från 1 och uppåt. Byggs en punkt flyttar de följande ner, så
  hänvisa hellre till punktens namn än till numret.

## Så läses listan

Spelarna har i dag ett rikt språk för vad de **tror** om de andra och ett fattigt
för vad de **gör**. Av speltaktikens tal beskriver de flesta en tro:
`synrisk_lägst` och `synrisk_högst` (hur ofta jag räknar med att bli synad),
`bluff_oppning` (hur ofta jag tror att en öppning är falsk) och klivtalen (hur
klivet flyttar min bild av påståendet). Bara två beskriver en handling:
`avstå_titt_andel` och `bluffkliv`. Minnet var den tredje, men det hör nu till
profilen.

Därför känns många punkter nedan inte som vikter. Det finns tre sorter:

| Sort | Vad det är | Vad det kostar |
|---|---|---|
| **Tal** | En vikt eller tröskel som flyttar spelaren längs en axel den redan har | Litet. En rad i taktikfilen. |
| **Flagga** | Ett val mellan två kända vägar, som `bluffkliv` | Litet. En flagga och en gren i formeln. |
| **Skäl** | Ett drag vars värde ligger i vad det gör med nästa spelare eller med bilden av mig | Stort. Kräver att beslutet ser något utanför spelarens egen position. |

Ett skäl går inte att sätta som ett tal. Talet skulle bara säga *hur mycket* av
ett drag spelaren gör, inte *varför* den gör det. Att höja `oförutsägbarhet` gör
spelaren ojämnare, inte klokare.

## Punkterna

| # | Punkten | Kräver | Läge i dag |
|---|---|---|---|
| 1 | **Räknar med sina liv.** Man spelar annorlunda med ett liv kvar än med tre. | Att formeln ser `liv` | Halvt. `liv` finns i underlaget för taktikregler, men `decide_call` tar emot det och räknar inte med det. En taktik kan redan skriva en regel på liv. |
| 2 | **Räknar med antalet spelare.** Två mot varandra är ett annat spel än fem runt bordet. | Bordets storlek i beslutet | Inget. `CALL_ODDS` beror bara på påståendet och `_p_called` är en fast kurva. Antalet syns i loggen men når aldrig formeln. |
| 3 | **Tänker på vem som sitter efter.** Man ger gärna ett svårt påstående till den som leder eller bara har ett liv kvar. | Nästa spelare och dennes liv | Inget, utom vid fullt varv: där skickas nästa spelares namn med till agenten, men formeln läser det inte. |
| 4 | **Bedömer klivet.** Den som måste slå 54 och säger 61 är misstänkt, medan 66 kan vara ärligt. | Tro som flyttas av klivet | Byggt men avstängt. `klivvikt` och de tre klivandelarna står på noll. Notera att det är trosidan, inte görsidan. |
| 5 | **Väljer höjningens storlek med flit.** Man hoppar högt för att pressa, eller lägger sig strax under ett jobbigt tal. | Ett val bland lagliga påståenden, med ett skäl | Inget. `decide_raise` tar minsta lagliga eller drar ur tärningarnas fördelning. |
| 6 | **Bluffar frivilligt, också nedåt.** Man ljuger i öppningen, eller säger mindre än man har för att lägga en fälla. | Att påståendet blir ett val | Omöjligt i dag. `claim = shown` när det är lagligt, så en öppning är alltid sann och ett påstående under tärningarna finns inte. `bluff_oppning` är en tro om andras öppningar, inte ett eget drag. |
| 7 | **Bygger ett rykte och använder det.** Man är ärlig länge och bluffar sedan när det verkligen gäller. | En bild av mig i de andras huvuden, och ett val som spenderar den | Inget. Bedömaren tittar bara utåt. |
| 8 | **Uppfattar kroppsspråk och prat.** Tvekan, tonläge, hur länge någon tittar under locket. | En kanal som inte finns | Omöjligt utan en påhittad signal. Simulatorn har ingen kropp. En sådan signal skulle vara en ny mekanik, inte en taktik. |
| 9 | **Har andra mål än att överleva.** Hämnd, att slå ut en viss kompis, eller en vild chans för att det är roligt. | Ett mål som inte är egna liv | Inget. Allt värderas i egna liv, och `annans_liv_vikt` är symmetrisk. Underlaget finns: sammanställningen vet redan vem som synat vem. |
| 10 | **Bordets passivitet lärs inte in.** Att ett påstående gick ett helt varv utan syn är den starkaste signalen om hur passivt bordet är, och den når aldrig `_p_called`, som är en fast kurva. | Att sammanställningen räknar hur ofta bordet avstår | Inget. Hör till sammanställningen, inte till taktiken. |
| 11 | **Underspel.** Ett påstående under spelarens egna tärningar, sant men svagare än handen. | Samma som punkt 6 | Ordet finns i begreppslistan, men ingen taktik kan välja det. |
| 12 | **Kunskapen når inte valet att titta eller inte titta.** Den som vet att den bluffade har skäl att titta på de nya tärningarna: den måste veta vad den kan säga härnäst. Den som vet att påståendet var sant har skäl att höja utan att titta. | Att `decide_full_lap` får samma kunskap som `decide_lap_end` | Inget. Fakta om det egna påståendet finns i underlaget, men bara `decide_lap_end` läser dem. |
| 13 | **Förutseende ska gälla även slå.** I dag räknar bara skicka vidare med vilka som sitter efter. Den som slår får också spelare efter sig som kan syna, men det syns inte i värdet av att slå. Så fort förutseende är över 0 slår spelaren därför för ofta. | Att `slå` får platsen, alltså `svar_kvar` och `tittade`, som `skicka` redan får. Låt båda svaren räkna med platsen. | Inget. `decide_response` värderar `slå` med `_hold_value` utan platsen. Alla profiler har 0, så felet sover; tills det är byggt bör `förutseende` stå på 0. |
| 14 | **Försiktighet rör bara synen.** Talet sänker försprånget som en syn får (`inertia`), och når inget annat: inte `skicka`, inte `slå`, inte höjningens storlek och inte påståendet. En försiktig spelare synar mindre men bär, skickar och höjer som en orädd. | Att vi bestämmer om den ska gälla något mer än synen | Inget. `inertia()` läses i `decide_call`, `decide_response` och `decide_lap_end`, och ingen annanstans. Kommentaren i profilprovet i `styrfiler.md` säger "hur dyrt det känns att förlora ett liv", vilket låter bredare än det är. |
| 15 | **Villkor på fler saker i taktikreglerna.** I dag prövar en regel påståendet, livet, vinsten, förlusten, vinstchansen, styrkan, nivån, platsen i varvet och fakta om det egna påståendet. Två saker till skulle gå att pröva: antal spelare kvar, och om den som satte påståendet tittade. Frågan är om `spelare_kvar` får användas redan nu, eller om det ska vänta tills fler än fem spelare kan mötas. | Att `spelare_kvar` finns i underlaget för taktikreglerna | Inget. Ingen taktikregel använder `spelare_kvar`, och underlaget har det inte. |
| 16 | **Ska `spelregler:` vara en daterad etikett eller en hash av regeltexten?** En daterad etikett säger när texten lästes, en hash säger vilken text det var. | Ett beslut om vad etiketten ska betyda | Daterad etikett i alla åtta taktikfilerna (`meier-2026-12`). |
| 17 | **Statistiktilltro överlappar motståndarprofilering.** Båda talen styr hur mycket bilden av motståndaren väger mot tärningarna. | Talen får var sin uppgift: statistiktilltro väger tärningarna mot bordets erfarenhet, motståndarprofilering väger in den enskilda motståndaren ovanpå | Inget. `BasePolicy.belief` väger ihop allt med ett tal. |
| 18 | **Låt flera spelare dela profil, som de redan kan dela speltaktik.** En spelare blir då ett namn som pekar på en profil och en speltaktik. Samma profil kan prövas med olika taktiker, och tvärtom. | Att profilvärdena får egna filer som spelarna pekar på, och att "profil" bara betyder de sex värdena, inte värdena plus speltaktiken. Profilens namn ska inte skickas till LLM:en, så att den inte spelar en karikatyr | Inget. Varje spelare har sina egna värden i sin fil, och `begrepp.md` räknar speltaktiken till profilen. |
| 19 | **`spelaren.md` saknar ett lås mot formeln.** Filen har tio tabeller och ett antal trösklar, och ingen av dem räknas om av någon test. Grannfilerna är skyddade: `tests/test_docs.py` räknar om tabellerna i `om-meier-simulatorn.md` och `agent-model.md` ur `CALL_ODDS` och `BasePolicy`. | Att en test räknar om varje tabell i `spelaren.md` ur `Tal`, `AgentParams`, `CALL_ODDS` och `decide_response`, i samma form som `test_axel_section_tables_match_the_policy`. Alla går att räkna om: försiktighet 61/64, synförsprång 61/62/63, svaj 97/3/0 och 68/22/10, `annans_liv_vikt` 63/61, klivkurvan 65/56/47 % och bluffklivets fördelning 10/47/37/6 %. Samma test kan pröva att innehållsförteckningens länkar pekar på rubriker som finns. | Inget. Tabellerna stämmer med koden 2026-11-26 när de räknas om för hand, men inget larmar när de glider. |
| 20 | **Klivtalen räknas som antaganden i koden men som beteende i `spelaren.md`.** `kliv_ett`, `kliv_mellan` och `kliv_stort` ligger under `antaganden:` i filen, och `styrfiler.md` säger "kurvan är ett antagande om bordet, vikten ett beteende". `spelaren.md` kallar dem allihop beteende, och översikten räknar bara upp två antaganden. | Att översikten under Antaganden tar upp klivkurvan, och att avsnittet om klivvikt delas så att kurvan står som antagande och `klivvikt` som beteende. | Inget. `ANTAGANDEN` i `meier/taktik.py` har de tre; översikten i `spelaren.md` beskriver 8 punkter för 11 tal och en flagga. |
| 21 | **Ett tal, tre namn.** `annans_liv_vikt` kallas "Värdet av andras liv" i `spelaren.md`, "Annans liv väger" i gränssnittet och vid sitt nyckelnamn i avsnittsrubriken. Den som läser texten och sedan öppnar taktikfliken hittar inte namnet. | Ett beslut om ordet — "Annans liv väger" (det gränssnittet visar) eller "Värdet av andras liv" — och samma ord i `spelaren.md`, `MENINGAR` i `meier/taktik.py` och `begrepp.md`. | Inget. "Värdet av andras liv" finns bara i `spelaren.md`; gränssnittet visar `rad.namn` ur `MENINGAR`. |
| 22 | **Ett liv är inte alltid −1.** Spelvärdet mäts i liv, och `spelaren.md` säger att ett eget liv är −1. Koden räknar med den förväntade livsförlusten, och `l_lose` ligger på 1,03–1,67 för vanliga påståenden eftersom Meier kan komma upp och kostar två liv. Dokumentets egen tabell visar `syna −1,02`, alltså mindre än ett liv. | Att Spelvärde-avsnittet säger att ett liv kostar två vid Meier och att tabellerna räknar med förväntad livsförlust — eller att texten håller sig till idealet och säger att den gör det. | Inget. `lives_lost` ger 2 när Meier är med på endera sidan, och `CALL_ODDS` viktar in det per påstående. |
| 23 | **"Varje gång" i Spelvärde-avsnittet är för brett.** Meningen säger att spelaren varje gång räknar ut ett spelvärde för varje val och tar det högsta. Tre undantag står i samma dokument: en taktikregel prövas före uträkningen, vid Meier finns bara två val, och en LLM-spelare räknar inget. | Att meningen säger "när ingen taktikregel gäller" och att den nämner att Meier har två val. | Inget. `decide_response` returnerar taktikregeln innan alternativen värderas, och `slå` finns inte när påståendet är Meier. |
| 24 | **"Svaj" är ett ord utan glosa.** `spelaren.md` och etiketten i taktikfliken ("Svaj i spelvärde") använder ordet, men `begrepp.md` har bara `Slump (jitter)`. | Ett beslut: antingen en glosrad för svajet — profilens oförutsägbarhet gånger speltaktikens `svaj_i_spelvärde` — eller att ordet byts ut i texten och i `MENINGAR`. | Inget. Namnet kommer ur `MENINGAR` i `meier/taktik.py`, och glosan finns inte. |
| 25 | **Två tabeller som är spegelbilder.** Avsnitten om motståndarprofilering och statistiktilltro säger att talen handlar om olika saker, men tabellerna ger samma trösklar när 0 byts mot 1: 63/63, 61/64 och 54/65. | Att texten säger att talen vrider samma axel tills punkt 17 är byggd, eller att tabellerna får olika svar när talen får var sin uppgift. | Inget. `belief` väger ihop dem, se punkt 17. |
| 26 | **Småfel i `spelaren.md` och `begrepp.md`.** "exvis" i exemplet under `annans_liv_vikt` (troligen "till exempel"), "Den har tre delar" som inte nämner fältet `beskrivning`, glosan Spelvärde som säger "per svar" fast Meier har två val och en taktikregel kan avgöra utan uträkning, rubriken "Taktikregler" som finns två gånger (den andra får ankaret `#taktikregler-1`), och ett mellanslag sist i "## Profilerna värden ". | En genomläsning av de tre ställena, med ett ordval som håller när punkt 23 är byggd. | Inget. Funna 2026-11-26 vid genomgången av filen. |
| 27 | **Två taktiker till.** `troskel` synar när tron går över en tröskel, och `min_hojning` höjer alltid minsta lagliga. Med dem behövs en andra formel, och först då är det värt att bygga ett uttrycksspråk i filen. | Att de två taktikerna finns, och en formel som går att skriva i taktikfilen | Inget. Talen är tal, och formeln bor i koden. |
| 28 | **Promptarna blir filer.** En delad regeltext som ett test vaktar mot `legality.py`, och `{spelstil}` renderat ur profilvärdena. | Att prompttexten flyttar ur koden, och att ett test jämför den med `legality.py` | Inget. Prompten byggs i koden. |
| 29 | **Ta bort den döda syn-grenen i `BasePolicy.decide_full_lap`.** Vid ett fullt varv med Meier frågas spelaren aldrig: `announce_full_lap` kastar fel innan policyn anropas, och `Session._after_claim` loggar ett Meier-varv och slår om. Raden `Decision("syna", ...)` kan alltså aldrig nås. | Att grenen tas bort innan taktiken blir en fil, så att ingen död gren flyttar in i en mall | Inget. Grenen finns kvar i `decide_full_lap`. |
| 30 | **Ordningen i historiken.** Bedömaren ser summor, inte i vilken ordning sakerna hände, så en motståndare som bluffade tidigt och skärpte sig sent ser likadan ut som en som gjorde tvärtom. Ett fönster över de senaste avslöjandena är inte samma sak: inom fönstret väger allt lika. | Att bedömaren väger efter när sakerna hände | Inget. `OpponentStats` summerar, och `windowed` klipper bara bort det gamla. |
| 31 | **`nära` som spelrum.** Taktikens rekommendation plus de drag som ligger inom en marginal. | Att spelrummet finns (se punkt 32) och att marginalen mäts | Inget. Uppskjutet tills `visa` och `följ` är mätta. |
| 32 | **Spelrum per serie: `visa` och `följ`.** I dag finns bara `ingen`, som är dagens beteende. `visa` ger modellen dragen och taktikens rekommendation, `följ` samma sak med instruktionen att följa den. `följ` är ombedd, inte tvingad: tvingar motorn fram draget mäter läget inget. Se `agent-model.md` 9.3. | Att serien kan slås på med ett spelrum, och att valet loggas | Inget. Ingen `spelrum` finns i koden. |
| 33 | **Motståndarens liv väger olika på olika bord.** `annans_liv_vikt` är ett fast tal per speltaktik, men det rätta talet beror på bordet: min andel av bordets återstående liv är `mina liv / motståndarnas liv`, alltså 0,33 vid fyra spelare med fulla liv, 0,50 vid tre och 1,00 i duellen, där hans förlust och min vinst är samma sak. Standardens 0,5 är trespelarbordets tal. | Att motorn skickar motståndarnas liv till policyn | Inget. Varje väntevärde i spelet ändras, så serier före och efter går inte att jämföra. Samma lucka syns i `l_lose`: formeln vet inte att ett liv kan vara det sista, så en syn som eliminerar kostar lika mycket som en som sårar. |
