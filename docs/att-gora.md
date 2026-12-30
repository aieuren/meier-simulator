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

- En punkt per nummer, i den ordning den kom in. Varje punkt är en kort lista,
  inte en tabellrad: texten blir för lång att läsa i kolumner.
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

1. **Räknar med sina liv.** Man spelar annorlunda med ett liv kvar än med tre.
   - Kräver: att formeln ser `liv`
   - Läge i dag: halvt. `liv` finns i underlaget för taktikregler, men `decide_call` tar emot det och räknar inte med det. En taktik kan redan skriva en regel på liv.

2. **Räknar med hela bordet, inte bara ringen fram till bäraren.** Antalet som kan syna räknas in i värdet av att bära ett påstående — men bara det antal som syns i underlaget, alltså avståndet fram till den förra bäraren. Den som slår blir själv bärare, och då kan hela bordet utom en syna.
   - Kräver: bordets storlek i underlaget, inte bara avståndet till bäraren
   - Läge i dag: delvis. `_p_testad` räknar `1 - (1 - p) ** svar_kvar` för alla spelare, men slaget värderas med samma avstånd och underskattar där.

3. **Tänker på vem som sitter efter.** Man ger gärna ett svårt påstående till den som leder eller bara har ett liv kvar.
   - Kräver: nästa spelare och dennes liv
   - Läge i dag: inget, utom vid fullt varv: där skickas nästa spelares namn med till agenten, men formeln läser det inte.

4. **Bedömer klivet.** Den som måste slå 54 och säger 61 är misstänkt, medan 66 kan vara ärligt.
   - Kräver: tro som flyttas av klivet
   - Läge i dag: byggt men avstängt. `klivvikt` och de tre klivandelarna står på noll. Notera att det är trosidan, inte görsidan.

5. **Väljer höjningens storlek med flit.** Man hoppar högt för att pressa, eller lägger sig strax under ett jobbigt tal.
   - Kräver: ett val bland lagliga påståenden, med ett skäl
   - Läge i dag: inget. `decide_raise` tar minsta lagliga eller drar ur tärningarnas fördelning.

6. **Bluffar frivilligt, också nedåt.** Man ljuger i öppningen, eller säger mindre än man har för att lägga en fälla.
   - Kräver: att påståendet blir ett val
   - Läge i dag: omöjligt i dag. `claim = shown` när det är lagligt, så en öppning är alltid sann och ett påstående under tärningarna finns inte. `bluff_oppning` är en tro om andras öppningar, inte ett eget drag.

7. **Bygger ett rykte och använder det.** Man är ärlig länge och bluffar sedan när det verkligen gäller.
   - Kräver: en bild av mig i de andras huvuden, och ett val som spenderar den
   - Läge i dag: inget. Bedömaren tittar bara utåt.

8. **Uppfattar kroppsspråk och prat.** Tvekan, tonläge, hur länge någon tittar under locket.
   - Kräver: en kanal som inte finns
   - Läge i dag: omöjligt utan en påhittad signal. Simulatorn har ingen kropp. En sådan signal skulle vara en ny mekanik, inte en taktik.

9. **Har andra mål än att överleva.** Hämnd, att slå ut en viss kompis, eller en vild chans för att det är roligt.
   - Kräver: ett mål som inte är egna liv
   - Läge i dag: inget. Allt värderas i egna liv, och `annans_liv_vikt` är symmetrisk. Underlaget finns: sammanställningen vet redan vem som synat vem.

10. **Bordets passivitet lärs inte in.** Att ett påstående gick ett helt varv utan syn är den starkaste signalen om hur passivt bordet är, och den når aldrig `_p_called`, som är en fast kurva.
   - Kräver: att sammanställningen räknar hur ofta bordet avstår
   - Läge i dag: inget. Hör till sammanställningen, inte till taktiken.

11. **Underspel.** Ett påstående under spelarens egna tärningar, sant men svagare än handen.
   - Kräver: samma som **Bluffar frivilligt, också nedåt**
   - Läge i dag: ordet finns i begreppslistan, men ingen taktik kan välja det.

12. **Kunskapen når inte valet att titta eller inte titta.** Den som vet att den bluffade har skäl att titta på de nya tärningarna: den måste veta vad den kan säga härnäst. Den som vet att påståendet var sant har skäl att höja utan att titta.
   - Kräver: att `decide_full_lap` får samma kunskap som `decide_lap_end`
   - Läge i dag: inget. Fakta om det egna påståendet finns i underlaget, men bara `decide_lap_end` läser dem.

13. **Försiktighet rör bara synen.** Talet sänker försprånget som en syn får (`inertia`), och når inget annat: inte `skicka`, inte `slå`, inte höjningens storlek och inte påståendet. En försiktig spelare synar mindre men bär, skickar och höjer som en orädd.
   - Kräver: att vi bestämmer om den ska gälla något mer än synen
   - Läge i dag: inget. `inertia()` läses i `decide_call`, `decide_response` och `decide_lap_end`, och ingen annanstans. Kommentaren i profilprovet i `styrfiler.md` säger "hur dyrt det känns att förlora ett liv", vilket låter bredare än det är.

14. **Villkor på fler saker i taktikreglerna.** I dag prövar en regel påståendet, livet, vinsten, förlusten, vinstchansen, styrkan, nivån, platsen i varvet och fakta om det egna påståendet. Två saker till skulle gå att pröva: antal spelare kvar, och om den som satte påståendet tittade. Frågan är om `spelare_kvar` får användas redan nu, eller om det ska vänta tills fler än fem spelare kan mötas.
   - Kräver: att `spelare_kvar` finns i underlaget för taktikreglerna
   - Läge i dag: inget. Ingen taktikregel använder `spelare_kvar`, och underlaget har det inte.

15. **Ska `spelregler:` vara en daterad etikett eller en hash av regeltexten?** En daterad etikett säger när texten lästes, en hash säger vilken text det var.
   - Kräver: ett beslut om vad etiketten ska betyda
   - Läge i dag: daterad etikett i alla åtta taktikfilerna (`meier-2026-12`).

16. **Statistiktilltro överlappar motståndarprofilering.** Båda talen styr hur mycket bilden av motståndaren väger mot tärningarna.
   - Kräver: talen får var sin uppgift: statistiktilltro väger tärningarna mot bordets erfarenhet, motståndarprofilering väger in den enskilda motståndaren ovanpå
   - Läge i dag: inget. `BasePolicy.belief` väger ihop allt med ett tal.

17. **Två bildtabeller går inte att låsa än.** `spelaren.md` har nu ett lås: `tests/test_spelaren.py` räknar om nio av tabellerna och innehållsförteckningens länkar. Kvar är tröskeltabellerna för motståndarprofilering och statistiktilltro, som inte går att räkna om ur en enda kodväg: `belief` har ett tal och profileringen sitter i bedömaren, så de tabellerna är skolboksexempel.
   - Kräver: att talen får var sin uppgift, så att tabellerna får en kodväg och kan låsas som de andra. Se **Statistiktilltro överlappar motståndarprofilering**.
   - Läge i dag: delvis: nio tabeller och ankarna är låsta, de två spegelbilderna inte.

18. **Klivtalen räknas som antaganden i koden men som beteende i `spelaren.md`.** `kliv_ett`, `kliv_mellan` och `kliv_stort` ligger under `antaganden:` i filen, och `styrfiler.md` säger "kurvan är ett antagande om bordet, vikten ett beteende". `spelaren.md` kallar dem allihop beteende, och översikten räknar bara upp två antaganden.
   - Kräver: att översikten under Antaganden tar upp klivkurvan, och att avsnittet om klivvikt delas så att kurvan står som antagande och `klivvikt` som beteende.
   - Läge i dag: inget. `ANTAGANDEN` i `meier/taktik.py` har de tre; översikten i `spelaren.md` beskriver 8 punkter för 11 tal och en flagga.

19. **Ett liv är inte alltid −1.** Spelvärdet mäts i liv, och `spelaren.md` säger att ett eget liv är −1. Koden räknar med den förväntade livsförlusten, och `l_lose` ligger på 1,03–1,67 för vanliga påståenden eftersom Meier kan komma upp och kostar två liv. Dokumentets egen tabell visar `syna −1,02`, alltså mindre än ett liv.
   - Kräver: att Spelvärde-avsnittet säger att ett liv kostar två vid Meier och att tabellerna räknar med förväntad livsförlust — eller att texten håller sig till idealet och säger att den gör det.
   - Läge i dag: inget. `lives_lost` ger 2 när Meier är med på endera sidan, och `CALL_ODDS` viktar in det per påstående.

20. **"Varje gång" i Spelvärde-avsnittet är för brett.** Meningen säger att spelaren varje gång räknar ut ett spelvärde för varje val och tar det högsta. Tre undantag står i samma dokument: en taktikregel prövas före uträkningen, vid Meier finns bara två val, och en LLM-spelare räknar inget.
   - Kräver: att meningen säger "när ingen taktikregel gäller" och att den nämner att Meier har två val.
   - Läge i dag: inget. `decide_response` returnerar taktikregeln innan alternativen värderas, och `slå` finns inte när påståendet är Meier.

21. **Två tabeller som är spegelbilder.** Avsnitten om motståndarprofilering och statistiktilltro säger att talen handlar om olika saker, men tabellerna ger samma trösklar när 0 byts mot 1: 63/63, 61/64 och 54/65.
   - Kräver: att texten säger att talen vrider samma axel tills talen får var sin uppgift, eller att tabellerna får olika svar när talen får var sin uppgift.
   - Läge i dag: inget. `belief` väger ihop dem, se **Statistiktilltro överlappar motståndarprofilering**.

22. **Småfel i `spelaren.md` och `begrepp.md`.** "exvis" i exemplet under `annans_liv_vikt` (troligen "till exempel"), "Den har tre delar" som inte nämner fältet `beskrivning`, glosan Spelvärde som säger "per svar" fast Meier har två val och en taktikregel kan avgöra utan uträkning, rubriken "Taktikregler" som finns två gånger (den andra får ankaret `#taktikregler-1`), och ett mellanslag sist i "## Profilerna värden ".
   - Kräver: en genomläsning av de tre ställena, med ett ordval som håller när **"Varje gång" i Spelvärde-avsnittet är för brett** är byggd.
   - Läge i dag: inget. Funna 2026-11-26 vid genomgången av filen.

23. **Två taktiker till.** `troskel` synar när tron går över en tröskel, och `min_hojning` höjer alltid minsta lagliga. Med dem behövs en andra formel, och först då är det värt att bygga ett uttrycksspråk i filen.
   - Kräver: att de två taktikerna finns, och en formel som går att skriva i taktikfilen
   - Läge i dag: inget. Talen är tal, och formeln bor i koden.

24. **Promptarna blir filer.** En delad regeltext som ett test vaktar mot `legality.py`, och `{spelstil}` renderat ur profilvärdena.
   - Kräver: att prompttexten flyttar ur koden, och att ett test jämför den med `legality.py`
   - Läge i dag: inget. Prompten byggs i koden.

25. **Ordningen i historiken.** Bedömaren ser summor, inte i vilken ordning sakerna hände, så en motståndare som bluffade tidigt och skärpte sig sent ser likadan ut som en som gjorde tvärtom. Ett fönster över de senaste avslöjandena är inte samma sak: inom fönstret väger allt lika.
   - Kräver: att bedömaren väger efter när sakerna hände
   - Läge i dag: inget. `OpponentStats` summerar, och `windowed` klipper bara bort det gamla.

26. **`nära` som spelrum.** Taktikens rekommendation plus de drag som ligger inom en marginal.
   - Kräver: att spelrummet finns (se **Spelrum per serie**) och att marginalen mäts
   - Läge i dag: inget. Uppskjutet tills `visa` och `följ` är mätta.

27. **Spelrum per serie: `visa` och `följ`.** I dag finns bara `ingen`, som är dagens beteende. `visa` ger modellen dragen och taktikens rekommendation, `följ` samma sak med instruktionen att följa den. `följ` är ombedd, inte tvingad: tvingar motorn fram draget mäter läget inget. Se `agent-model.md` 9.3.
   - Kräver: att serien kan slås på med ett spelrum, och att valet loggas
   - Läge i dag: inget. Ingen `spelrum` finns i koden.

28. **Motståndarens liv väger olika på olika bord.** `annans_liv_vikt` är ett fast tal per speltaktik, men det rätta talet beror på bordet: min andel av bordets återstående liv är `mina liv / motståndarnas liv`, alltså 0,33 vid fyra spelare med fulla liv, 0,50 vid tre och 1,00 i duellen, där hans förlust och min vinst är samma sak. Standardens 0,5 är trespelarbordets tal.
   - Kräver: att motorn skickar motståndarnas liv till policyn
   - Läge i dag: inget. Varje väntevärde i spelet ändras, så serier före och efter går inte att jämföra. Samma lucka syns i `l_lose`: formeln vet inte att ett liv kan vara det sista, så en syn som eliminerar kostar lika mycket som en som sårar.

29. **`synförsprång` har ett annat namn i en lista.** Översikten under Beteende kallar talet "Synlust", medan avsnittet, tabellen, gränssnittet och `begrepp.md` säger synförsprång. Samma sorts glidning som Värdet av annans liv hade.
   - Kräver: ett beslut om ordet, sannolikt synförsprång som resten av filen, och en rad i listan som säger det.
   - Läge i dag: inget. "Synlust" finns bara i den listan.
30. **Taktikregler för slumpspelare.** I dag dras bara talen: alla slumpspelare
    spelar de regler som taktikfilerna har, utan dubbletter (`gemensamma_regler()`
    i `meier/slump.py`), och bara `bluffkliv` lottas. Reglerna är alltså en
    gemensam nämnare i stället för en del av draget.
   - Kräver: ett beslut om reglerna ska hållas fasta, lottas som `bluffkliv`,
     eller dras ur filerna som en uppsättning
   - Läge i dag: fasta. Fyra unika regler, och `misstänksam`s regel om svag
     styrka gäller därför alla slumpspelare.

31. **Taktikens tal syns inte i simuleringsraden.** Matchprotokollet bär
    `players[].taktik_tal`, men simuleringsraden (`simulering._spelare`) sparar
    bara taktikens namn. Dras talen står det `dragen` om alla slumpspelare, och då
    går det inte att i Simuleringsanalys fråga vilka taktittal som vann.
   - Kräver: att `taktik_tal` skrivs i `sim_player`-raden och blir en frågbar
     kolumn i `simanalys`
   - Läge i dag: inget. Namnet räcker så länge taktiken är en fil.

32. **`synrisk_lägst` ersätts med en hårdkodad nolla.** Kurvan för antagen
    synrisk börjar i 0 i stället för i ett tal: ett så lågt påstående som 31
    antas ingen syna. Kvar som tal blir bara `synrisk_högst`, toppen vid Meier.
   - Kräver: att `_synrisk` i `policy.py` börjar på 0, att fältet försvinner ur
     `Tal`, de sju taktikfilerna, gränssnittets tabell och `styrfiler.md` avsnitt
     4, och att `RIMLIGT` i `slump.py` tappar en post (tio tal kvar att dra)
   - Läge i dag: `synrisk_lägst` är 0,05–0,15 i filerna och utgör kurvans värde
     vid 31. Kravet `synrisk_lägst <= synrisk_högst` försvinner med fältet.

33. **Ingen borde syna 31.** 31 är det lägsta påståendet i ordningen, och en syn
    på det vinner bara mot en bluff som nästan aldrig finns. Undantaget är den
    som själv satte påståendet och vet att det är falskt; det avgör bägaren
    tillbaka redan i dag.
   - Kräver: ett beslut om det ska vara en taktikregel (`påståendet är 31 ->
     skicka`), ett golv i formeln, eller en spärr i `decide_call`
   - Läge i dag: inget. Spelaren kan syna 31 om formeln säger att det är det
     minst dåliga draget, och en LLM-spelare kan göra det fritt.

