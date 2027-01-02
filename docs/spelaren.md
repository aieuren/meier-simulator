# Så fungerar en spelare i Meier-simulatorn

## Innehåll

Först vad talen mäter, sedan profilens värden och speltaktikens.

- [Spelvärde](#spelvärde) – vad talen mäter, och varför ett värde kan vara
  negativt
- [Profil](#profil) och [speltaktik](#speltaktik) – vad som hör till vem

Profilernas värden: [försiktighet](#profil-värde-försiktighet) ·
[oförutsägbarhet](#profil-värde-oförutsägbarhet) ·
[motståndarkoll](#profil-värde-motståndarkoll) · [minne](#profil-värde-minne)

Speltaktikernas värden: [risken att bli synad](#antagande-justerad-risk-att-bli-synad) ·
[bluff i öppningen](#antagande-bluffrisk_öppning) ·
[misstro mot små höjningar](#antagande-misstro_mot_små_höjningar) ·
[värdet av annans liv](#beteende-attribut-värdet-av-annans-liv) ·
[slumpmarginal för spelvärde](#beteende-attribut-slumpmarginal-för-spelvärde) ·
[avstå titt](#beteende-attribut-avstå_titt_andel) ·
[bluffkliv](#beteende-attribut-bluffkliv) ·
[taktikregler](#taktikregler-i-filen)

## Profil och speltaktik

En spelare försöker varje gång att göra ett så bra val som möjligt mellan valen att syna ett påstående, skicka vidare tärningarna orörda eller slå om tärningarna. Spelarna gör det på lite olika sätt utifrån sin profil och den speltaktik spelaren använder och genom att ge de olika valen var sitt spelvärde.

Profilen och speltaktiken samverkar ibland. Speltaktiken kan till exempel tillåta att spelaren höjer utan att titta högst varannan gång. En helt oförutsägbar spelare gör det då så ofta, en halvt oförutsägbar hälften så ofta och en helt förutsägbar aldrig. Två spelare med samma speltaktik kan därför spela olika.

Beskrivningen gäller spelare som räknar fram sina svar. Man kan också låta en AI (LLM) spela. Då läser AI:n om profilen och en del av talen, men väljer svar själv i stället för att räkna.

### Spelvärde

Varje gång en spelare ska välja mellan att syna, skicka vidare och slå om räknar spelaren ut ett **spelvärde** för varje val, och tar det som har högst. Spelvärdet säger hur bra ett val är för spelaren i snitt. Undantagen står längre fram: en taktikregel prövas före uträkningen, över Meier finns inget att höja, och en LLM-spelare väljer själv i stället för att räkna.

Skalan bygger på liv, eftersom det är liv som avgör en match. Att förlora ett eget liv är −1. Undantaget är när påståendet eller tärningarna kan vara Meier: då kostar en förlust två liv, och spelaren räknar med den förväntade förlusten, som ligger mellan ett och två. När någon annan förlorar ett liv är det ett plus, och hur stort bestäms av "Värdet av annans liv" i speltaktiken. I exemplen här är Värdet av annans liv satt till +0,5. Alltså är någon annans liv, och förlusten av det, i exemplen hälften så mycket som ett eget liv.

**Syna:** Säg att spelaren tror att påståendet är falskt 4 gånger av 10.

- 4 gånger har då spelaren rätt, och någon annan förlorar ett liv: 4 × 0,5 = +2.
- 6 gånger har spelaren alltså fel, och förlorar själv ett liv: 6 × −1 = −6.
- Tillsammans −4 på 10 gånger. Spelvärdet är **−0,4**.

**Skicka vidare:** Nu är det spelaren som står för samma påstående, men det händer bara något om nästa spelare synar. Säg att spelaren bedömer att nästa spelare synar påståendet 5 gånger av 10.

- 3 av de 5 är påståendet sant, säger vi, och den som synade förlorar ett liv: 3 × 0,5 = +1,5.
- 2 av de 5 är det falskt, och spelaren förlorar själv ett liv: 2 × −1 = −2.
- Tillsammans −0,5 på 10 gånger. Spelvärdet är **−0,05**.

**Slå:** Räknas ut som skicka vidare, men nu för ett högre påstående eftersom man alltid måste höja i Meier. Det är oftare falskt och synas oftare, så spelvärdet blir ofta lägre. Säg **−0,1**.

Här kommer alltså spelaren att skicka vidare, eftersom spelvärdet för skicka (−0,05) var det högsta av de tre. 

### Profil

Profilen beskriver grundläggande egenskaper i hur spelaren spelar vid bordet. Den har fyra värden:

- **Försiktighet** (`försiktighet`): hur tungt spelaren väger sitt eget liv när spelaren räknar.
- **Oförutsägbarhet** (`oförutsägbarhet`): hur mycket slumpen får bestämma.
- **Motståndarkoll** (`motståndarkoll`): hur mycket spelaren tänker på de andra.
- **Minne** (`minne`): hur långt tillbaka spelaren minns vad andra avslöjats med,
  angivet i antal.

Alla fyra hör till personen och följer med även när spelaren byter speltaktik. Det som
skiljer dem åt är enheten: tre mäts mellan 0 och 1, och minnet anges i antal
avslöjanden.

### Speltaktik

Speltaktiken säger hur spelaren väger sina svar. Den har fyra delar.

#### Beskrivning

Några rader i ord om hur spelaren spelar. Beskrivningen går till LLM-spelarens
prompt och visas i gränssnittet; regelspelarens uträkning rör den inte. Säger
texten och talen olika saker gäller talen.

#### Antaganden

- **Justerad risk att bli synad** (`synrisk_justering`): hur mycket oftare eller
  mer sällan än tärningarna säger spelaren räknar med att nästa spelare synar.
- **Antagen bluffrisk i öppningen** (`bluffrisk_öppning`): hur ofta spelaren tror
  att omgångens första påstående är en bluff.
- **Misstro mot små höjningar** (`misstro_mot_små_höjningar`): hur mycket mer
  spelaren misstänker bluff när höjningen är liten.

#### Beteende

- **Värdet av annans liv** (`annans_liv_vikt`): hur mycket det lockar att någon
  annan förlorar ett liv.
- **Slumpmarginal för spelvärde** (`svaj_i_spelvärde`): hur mycket slumpen som
  mest kan rubba uträkningen.
- **Avstå titt** (`avstå_titt_andel`): hur ofta spelaren som mest låter bli att titta på
  tärningarna.
- **Bluffkliv** (`bluffkliv`): om spelaren höjer så lite som möjligt eller efter vad som
  är troligt.

#### Taktikregler

Sådant spelaren alltid gör i vissa lägen, utan att räkna.

## Profilernas värden

### Profil-värde: försiktighet

**Betydelse:** Hur tungt spelarens eget liv väger när spelaren räknar. Anges från 0 till 1, där 0 är helt orädd och 1 är helt försiktig. Vikten är 0,5 + försiktigheten: ett halvt liv för den helt orädda, ett liv för den som står mittemellan och ett och ett halvt för den helt försiktiga.

**Varför den finns:** Den som synar och har fel förlorar själv ett liv. Vissa tar gärna den chansen, andra vill att det ska löna sig enligt uträkningen först. Försiktigheten är en del av hur spelaren är, och följer med även om spelaren byter speltaktik.

**Vad den påverkar:** Alla tre svaren. Vikten läggs på spelarens egen förlust, i synen, i att skicka vidare och i att slå, så en försiktig spelare kräver mer av alla tre. Vad spelaren vinner när spelaren har rätt rörs inte. Ett liv väger aldrig noll, så en orädd spelare är inte likgiltig för att förlora.

**Exempel:** Tre spelare har samma speltaktik men olika försiktighet. En syn på 63, där tärningarna ligger under påståendet i 58 fall av 100, är värd olika mycket för dem.

| Försiktighet | Eget liv väger | Synen på 63 är värd (liv) | Synar höjningar från |
| --: | --: | --: | --: |
| 0 | 0,5 | 0,07 | 62 |
| 0,5 | 1 | −0,16 | 63 |
| 1 | 1,5 | −0,38 | 64 |

Gränsen flyttar sig bara ett steg, för vikten träffar både synen och att skicka vidare. Det som ändras är hur dyr synen känns: den mittersta spelaren synar 63 trots att värdet är negativt, för att skicka vidare är ännu sämre där.

### Profil-värde: oförutsägbarhet

**Betydelse:** Hur mycket spelaren låter slumpen vara med och bestämma. Anges från 0 till 1, där 0 är att alltid spela likadant och 1 är så ojämnt som speltaktiken tillåter.

**Varför den finns:** Den som alltid gör samma sak i samma läge är lätt att genomskåda. Den som varierar sig är svårare att förutse, men väljer ibland ett svar som är lite sämre.

**Vad den påverkar:** Två saker, och speltaktiken avgör hur stort utslaget kan bli:

- **Vilket svar spelaren väljer.** Slumpen kan göra att spelaren tar ett annat svar som är nästan lika bra. Styrs av svaj_i_spelvärde.
- **Om spelaren tittar på tärningarna när spelaren höjer.** Ju mer oförutsägbar, desto oftare låter spelaren bli. Styrs av avstå_titt_andel.

**Exempel:** Tre spelare har samma speltaktik, med svaj_i_spelvärde=0,3 och avstå_titt_andel=0,5.

| Oförutsägbarhet | Synar en höjning till 63 | Tittar när spelaren höjer |
| --: | --: | --: |
| 0 | alltid | alltid |
| 0,5 | 93 % | 75 % |
| 1 | 69 % | 50 % |

### Profil-värde: motståndarkoll

**Betydelse:** Hur mycket spelaren tänker på de andra. Anges från 0 till 1, där 0 är att bara spela på tärningarna och 1 är att bara spela på sin bild av motståndaren.

**Varför den finns:** Tärningarna säger hur ofta ett påstående borde vara falskt. Bordet visar hur ofta det faktiskt är det, och den som ofta avslöjats med att bluffa är värd att syna oftare än den som brukar ha rätt. Vissa spelare lägger märke till sånt och använder det, andra spelar bara på oddsen. Samma tal styr också hur mycket spelaren tänker på **platsen**: att nästa spelare kan veta om påståendet håller.

**Så räknas tron:** Tron på att påståendet är falskt är en rak blandning av oddsen och bilden:

tro = (1 − motståndarkoll) × oddsen + motståndarkoll × bilden

- **oddsen** är hur ofta tärningarna säger att påståendet är falskt. De är spelets egen ordning, inte en mätning.
- **bilden** är vad spelaren tror om motståndaren. Den utgår från hur bordet brukar spela och går mot personen ju mer spelaren sett av personen: en bild byggd på en enda syn väger mindre än en byggd på tjugo. En motståndare som är lätt att förutse ger en skarpare bild än en som byter spel hela tiden.
- **vikten** är talet självt. Säger oddsen 50 % och bilden 90 % blir tron 50 % vid 0, 70 % vid 0,5 och 90 % vid 1.

**Vad den påverkar:** Två saker.

- **Tron på bluffen**, och därmed alla tre svaren. Bluffar motståndaren oftare än de andra vid bordet synar spelaren lägre påståenden, och bluffar motståndaren mer sällan synar spelaren bara högre.
- **Värdet av att skicka vidare när nästa spelare vet svaret.** Skickar spelaren vidare tar spelaren över ansvaret för påståendet, och bara nästa spelare kan fälla det. Är nästa spelare den som satte påståendet och har tittat, vet den spelaren om det är sant: ett falskt påstående synas då, och ett sant höjs över. Motståndarkollen avgör hur tungt det väger, och med 0 behandlas den som alla andra.

**Exempel:** Tre spelare har i övrigt samma tal. De möter en motståndare som bluffar dubbelt så ofta som bordet, och en som bluffar hälften så ofta.

| Motståndarkoll | Synar bluffaren från | Synar den ärliga från |
| --: | --: | --: |
| 0 | 63 | 63 |
| 0,5 | 54 | 21 – Meier |
| 1 | 32 | aldrig |

Med 0 är kolumnerna lika: bara tärningarna spelar. Ju högre motståndarkoll, desto längre ned synar spelaren en bluffare — och desto mer sällan synar spelaren en ärlig motståndare, för bilden säger att påståendet håller. Vid 0,5 synas den ärliga bara på Meier, och vid 1 aldrig.

### Profil-värde: minne

**Betydelse:** Hur långt tillbaka spelaren minns vad varje motståndare har avslöjats med. Anges i antal, så minne=20 betyder de 20 senaste gångerna någon synade och tärningarna visades. Utelämnas det minns spelaren hela serien.

**Varför den finns:** Folk ändrar sig. Den som bluffade mycket i början av kvällen kan spela ärligt nu. Med kort minne märker spelaren det snabbare, men har mindre att gå på och kan luras av några enstaka händelser. Med långt minne blir bilden stadigare, men trögare.

**Vad den påverkar:** Bilden av hur ofta en motståndare bluffar, och därmed när spelaren synar motståndaren. Hur ofta motståndaren själv synar minns spelaren alltid för hela serien. Är motståndarkoll=0 används inte bilden, och då spelar minnet ingen roll.

**Exempel:** En motståndare har avslöjats 30 gånger. Av de första 20 var 3 bluffar, av de senaste 10 var 8 det.

| minne | Spelaren har sett | Ser ut som |
| --- | --: | --- |
| hela serien | 11 bluffar av 30 (37 %) | bluffar ibland |
| 10 | 8 bluffar av 10 (80 %) | bluffar nästan jämt |

## Speltaktikernas värden

### Antagande: Justerad risk att bli synad

**Betydelse:** Hur mycket oftare eller mer sällan än tärningarna säger spelaren räknar med att **nästa spelare** synar påståendet. Nyckeln i taktikfilen heter `synrisk_justering` och anges från −1 till 1. Noll betyder att spelaren räknar med tärningarna: ett påstående synas lika ofta som det är falskt. −1 betyder att ingen någonsin synar, och 1 att fler synar — men aldrig säkert.

Talet gäller alltså en spelare, den som sitter efter. Skickar spelaren vidare tar nästa spelare över ansvaret för påståendet, och då är det den spelaren som betalar om någon längre fram synar. Därför spelar det ingen roll hur många som sitter vid bordet: bara nästa spelare kan fälla påståendet.

**Varför den finns:** Den som skickar vidare eller slår får stå för ett påstående, men förlorar bara liv om nästa spelare synar. Spelaren måste därför gissa hur ofta spelaren gör det. Tärningarna ger en utgångspunkt: ett påstående som oftast är falskt synas oftare än ett som oftast är sant, för synaren tjänar på det. Justeringen är spelarens egen tro om bordet — inte en mätning av tidigare matcher.

Det lägsta påståendet, 31, kan tärningarna aldrig visa mindre än, och då är risken alltid noll. Meier ligger i andra ändan: nästan varje slag under det, alltså synas det hur som helst, och där gör justeringen nästan ingen skillnad.

**Vad den påverkar:** Värdet av att skicka vidare och av att slå, men inte värdet av att syna. Ju högre risk spelaren räknar med, desto farligare blir det att stå för ett högt påstående, och desto hellre synar spelaren själv. För låga påståenden är det tvärtom: de är oftast sanna, så där är det bra att bli synad.

**Exempel:** Tre spelare har samma tal utom justeringen. Påståendet är 63, som tärningarna når i 42 fall av 100, alltså är falskt i 58.

| Justering | Skicka vidare är värt (liv) | Syna är värt (liv) | Spelaren |
| --: | --: | --: | --- |
| −0,54 | −0,10 | −0,16 | skickar vidare |
| −0,30 | −0,15 | −0,16 | skickar vidare |
| 0 | −0,21 | −0,16 | synar |

### Antagande: bluffrisk_öppning

**Betydelse:** Hur ofta spelaren tror att omgångens första påstående är en bluff. Nyckeln i taktikfilen heter `bluffrisk_öppning` och anges från 0 till 1, där 0 är att alltid tro på öppningen.

**Varför den finns:** Den som öppnar behöver inte höja över någon, och kan alltid säga sanningen. En bluff där är alltså frivillig. Därför säger tärningarnas odds inget om öppningen, och spelaren behöver ett eget antagande.

**Vad den påverkar:** Bara hur spelaren svarar på en öppning. Med ett lågt tal skickar spelaren oftast vidare. Ju högre talet är, desto mindre tror spelaren på öppningen, och till slut synar spelaren den.

**Exempel:** Tre spelare har i övrigt samma tal. Någon öppnar med 66.

| bluffrisk_öppning | Skicka vidare är värt (liv) | Syna är värt (liv) | Spelaren |
| --: | --: | --: | --- |
| 0 | 0,46 | −1,15 | skickar vidare |
| 0,3 | 0,08 | −0,65 | skickar vidare |
| 0,7 | −0,42 | 0,01 | synar |

### Antagande: misstro_mot_små_höjningar

**Betydelse:** Hur mycket mer spelaren misstänker bluff när höjningen är liten. Nyckeln i taktikfilen heter `misstro_mot_små_höjningar` och anges från 0 till 1. Med 0 går spelaren bara på oddsen. Ju högre tal, desto mer misstänkt är en höjning på ett eller två kliv. Stora hopp påverkas inte.

**Varför den finns:** Den som måste bluffa höjer helst så lite som möjligt, för låga påståenden synas mer sällan. Talet är spelarens antagande om hur stor del av bluffarna som tas med små kliv. Andelen halveras för varje steg, så ett kliv väger tyngst och ett långt hopp nästan ingenting. Det ersätter de tre klivtalen och deras vikt, som sade lika mycket om alla höjningar.

**Vad den påverkar:** Hur troligt spelaren tycker att ett påstående är falskt, och därmed vad spelaren synar. Misstron kan bara höja tron, aldrig sänka den, så talet 0 ger exakt tärningarnas odds. Det gäller bara höjningar där den som höjde har tittat: utan titt vet spelaren inte vad den kan säga, och då säger klivet ingenting. En öppning har inget kliv och bedöms som förut.

**Exempel:** Tron att påståendet är falskt, för en spelare med motståndarkoll 0. Höjningen läses som "från → till", och klivet är antalet steg mellan dem.

| Höjning | m = 0 | m = 0,5 | m = 1 |
| --- | --: | --: | --: |
| 31 → 32, ett kliv | 5 % | 22 % | 33 % |
| 31 → 66, fjorton kliv | 80 % | 80 % | 80 % |
| 61 → 62, ett kliv | 54 % | 78 % | 85 % |
| 61 → 66, fem kliv | 80 % | 80 % | 80 % |
| 44 → 33, ett kliv | 91 % | 92 % | 93 % |

Vid m = 0,5 synar en misstänksam spelare höjningen 61 → 62, som annars skickas vidare. Stora hopp rör sig inte alls.

### Beteende-attribut: Värdet av annans liv

**Betydelse:** Vad någon annans liv är värt i förhållande till ett eget. Nyckeln i taktikfilen heter `annans_liv_vikt`.

**Varför den finns:** I Meier är det bara dina egna liv som håller dig kvar i matchen. Att någon annan förlorar ett liv är bra för dig, men sällan lika viktigt som att behålla ditt eget. Talet säger hur mycket det är värt: 0,5 betyder hälften av ett eget liv, 1 betyder lika mycket.

**Vad den påverkar:** Spelaren väger hela tiden vad spelaren kan vinna mot vad spelaren kan förlora. Ju högre Värdet av annans liv är, desto mer lockar det att ta ett liv av någon annan, dvs desto lägre påståenden synar spelaren. Med ett lågt tal skickar spelaren oftare vidare.

**Exempel:** En spelare har Värdet av annans liv=0,5 och synar, med sina övriga tal, höjningar från 63 och uppåt. Med 1 i stället skulle spelaren syna redan från till exempel 62.

### Beteende-attribut: Slumpmarginal för spelvärde

**Betydelse:** Hur mycket slumpen som mest får rubba spelarens uträkning. Mäts i liv, så med en slumpmarginal på 0,3 kan ett svar se upp till 0,3 liv bättre eller sämre ut än det är. Nyckeln i taktikfilen heter `svaj_i_spelvärde`.

**Varför den finns:** En spelare som alltid följer uträkningen gör samma sak varje gång i samma läge, och då är spelaren lätt att genomskåda. Slumpmarginalen gör att spelaren ibland väljer ett annat svar som är nästan lika bra.

**Vad den påverkar:** Varje gång spelaren ska svara på ett påstående rubbas värdena lite av slumpen innan spelaren väljer. Hur mycket beror på oförutsägbarheten i profilen: en helt förutsägbar spelare får ingen marginal, en helt oförutsägbar får hela. När två svar är nästan lika bra kan marginalen avgöra. När ett svar är klart bäst ändrar det sällan något.

**Exempel:** Tre spelare har en slumpmarginal på 0,3 och i övrigt samma tal, men olika oförutsägbarhet. Någon har höjt till 63, där inget svar är klart bäst: synen är värd −0,16 liv, att skicka vidare −0,21 och att slå −0,31. Skillnaden mellan de två bästa är fem hundradelar, alltså långt mindre än marginalen.

| Oförutsägbarhet | Synar | Skickar vidare | Slår |
| --: | --: | --: | --: |
| 0 | alltid | aldrig | aldrig |
| 0,2 | 85 % | 15 % | aldrig |
| 0,5 | 62 % | 31 % | 6 % |

Vid 66 är synen klart bäst, och då synar alla tre varje gång.

### Beteende-attribut: avstå_titt_andel

**Betydelse:** Hur stor chansen som mest är att spelaren slår om och påstår något utan att titta på tärningarna. Anges från 0 till 1, så avstå_titt_andel=0,5 betyder högst varannan gång.

**Varför den finns:** Den som tittar vet vad spelaren har, och kan avslöja sig genom det spelaren säger. Den som låter bli att titta har inget att avslöja, men måste chansa. Vissa spelare gör det ibland för att vara svårare att genomskåda.

**Vad den påverkar:** Varje gång spelaren ska höja slår spelaren om tärningarna, och slumpen avgör om spelaren tittar innan spelaren säger något. Chansen beror också på oförutsägbarheten i profilen: en helt förutsägbar spelare tittar alltid, en helt oförutsägbar avstår så ofta som avstå_titt_andel säger. Den som öppnar en omgång har redan sett tärningarna och väljer inget.

**Exempel:** Tre spelare har avstå_titt_andel=0,5, men olika oförutsägbarhet.

| Oförutsägbarhet | Avstår från att titta |
| --: | --: |
| 0 | aldrig |
| 0,2 | 1 gång av 10 |
| 0,5 | 1 gång av 4 |

### Beteende-attribut: bluffkliv

**Betydelse:** Hur spelaren höjer när spelaren måste bluffa. Det är inget tal utan ett val mellan två sätt: minsta eller tärning.

**Varför den finns:** Den som slår måste höja, även när tärningarna inte räcker till. Den billigaste bluffen är att höja så lite som möjligt, för låga påståenden synas mer sällan. Men då kan de andra ana att små höjningar är bluffar. Den som i stället höjer efter vad som är statistiskt troligt är svårare att genomskåda, men riskerar oftare att bli synad.

**Vad den påverkar:** Vad spelaren säger när spelaren måste bluffa, eller när spelaren höjer utan att titta. Med minsta tar spelaren alltid minsta möjliga steg. Med tärning väljer spelaren slumpmässigt ett högre påstående, där vanliga slag väljs oftare än ovanliga. Räcker tärningarna till säger spelaren alltid vad de visar, oavsett bluffkliv.

**Exempel:** Två spelare måste höja över 61, men tärningarna visar bara 43.

| bluffkliv | Spelaren säger |
| --- | --- |
| minsta | alltid 62 |
| tärning | 62 (10 %), 63–65 (47 %), ett par (37 %) eller Meier (6 %) |

### Taktikregler i filen

**Betydelse:** Fasta regler som går före uträkningen, på formen ”om det här gäller, gör så här”. Spelaren läser dem uppifrån och ner, och den första som stämmer avgör. Stämmer ingen räknar spelaren som vanligt.

**Varför de finns:** Vissa saker är enklare att säga rakt ut än att räkna fram. Ibland vet spelaren till exempel om det egna påståendet är sant, men uträkningen går bara på tärningarnas odds.

**Vad de påverkar:** Om spelaren synar, skickar vidare eller slår. När en regel gäller spelar varken slumpen eller de andra talen någon roll för det valet. En regel kan bara använda det spelaren vet, till exempel påståendet, hur många liv spelaren har kvar och hur många som sitter efter. Den kan aldrig använda dolda tärningar.

**Exempel:** Tre exempel på regler.

| Om | Gör | Utan regeln |
| --- | --- | --- |
| jag sa påståendet och vet att det är falskt | syna | kan höja vidare, fast synen är riskfri |
| jag sa påståendet och vet att det är sant | slå | kan syna sig själv och förlora ett liv |
| påståendet är Meier | skicka vidare | synar oftast |
