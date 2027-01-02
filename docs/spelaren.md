# Så fungerar en spelare i Meier-simulatorn

## Innehåll

Först vad talen mäter, sedan profilens värden och speltaktikens.

- [Spelvärde](#spelvärde) – vad talen mäter, och varför ett värde kan vara
  negativt
- [Profil](#profil) och [speltaktik](#speltaktik) – vad som hör till vem

Profilernas värden: [försiktighet](#profil-värde-försiktighet) ·
[oförutsägbarhet](#profil-värde-oförutsägbarhet) ·
[motståndarprofilering](#profil-värde-motståndarprofilering) ·
[statistiktilltro](#profil-värde-statistiktilltro) ·
[förutseende](#profil-värde-förutseende) · [minne](#profil-värde-minne)

Speltaktikernas värden: [risken att bli synad](#antagande-justering-av-risken-att-bli-synad) ·
[bluff i öppningen](#antagande-bluff_oppning) ·
[kliven](#antagande-kliven) · [värdet av annans liv](#beteende-attribut-värdet-av-annans-liv) ·
[synförsprång](#beteende-attribut-synförsprång) ·
[slumpmarginal för spelvärde](#beteende-attribut-slumpmarginal-för-spelvärde) ·
[avstå titt](#beteende-attribut-avstå_titt_andel) ·
[bluffkliv](#beteende-attribut-bluffkliv) ·
[klivvikt](#beteende-attribut-klivvikt) ·
[taktikregler](#taktikregler-i-filen)

## Profil och speltaktik

En spelare försöker varje gång att göra ett så bra val som möjligt mellan valen att syna ett påstående, skicka vidare tärningarna orörda eller slå om tärningarna. Spelarna gör det på lite olika sätt utifrån sin profil och den speltaktik spelaren använder och genom att ge de olika valen var sitt spelvärde.

Profilen och speltaktiken samverkar ibland. Speltaktiken kan till exempel tillåta att spelaren höjer utan att titta högst varannan gång. En helt oförutsägbar spelare gör det då så ofta, en halvt oförutsägbar hälften så ofta och en helt förutsägbar aldrig. Två spelare med samma speltaktik kan därför spela olika.

Beskrivningen gäller spelare som räknar fram sina svar. Man kan också låta en AI (LLM) spela. Då läser AI:n om profilen och en del av talen, men väljer svar själv i stället för att räkna.

### Spelvärde

Varje gång en spelare ska välja mellan att syna, skicka vidare och slå om räknar hen ut ett **spelvärde** för varje val, och tar det som har högst. Spelvärdet säger hur bra ett val är för spelaren i snitt. Undantagen står längre fram: en taktikregel prövas före uträkningen, över Meier finns inget att höja, och en LLM-spelare väljer själv i stället för att räkna.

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

Profilen beskriver grundläggande egenskaper i hur spelaren spelar vid bordet. Den har sex värden:

- **Försiktighet** (`försiktighet`): hur ogärna hen chansar på en syn.
- **Oförutsägbarhet** (`oförutsägbarhet`): hur mycket slumpen får bestämma.
- **Motståndarprofilering** (`motståndarprofilering`): hur mycket bilden av en
  motståndare får påverka.
- **Statistiktilltro** (`statistiktilltro`): hur mycket hen litar på tärningarnas
  odds framför det som hänt vid bordet.
- **Förutseende** (`förutseende`): hur mycket hen tänker på vad nästa spelare vet.
- **Minne** (`minne`): hur långt tillbaka hen minns vad andra avslöjats med,
  angivet i antal.

Alla sex hör till personen och följer med även när hen byter speltaktik. Det som
skiljer dem åt är enheten: fem mäts mellan 0 och 1, och minnet anges i antal
avslöjanden.

### Speltaktik

Speltaktiken säger hur spelaren väger sina svar. Den har fyra delar.

#### Beskrivning

Några rader i ord om hur spelaren spelar. Beskrivningen går till LLM-spelarens
prompt och visas i gränssnittet; regelspelarens uträkning rör den inte. Säger
texten och talen olika saker gäller talen.

#### Antaganden

- **Risken att bli synad** (`synrisk_justering`): hur ofta hen räknar med att
  nästa spelare synar.
- **Bluff i öppningen** (`bluff_oppning`): hur ofta hen tror att omgångens första
  påstående är en bluff.
- **Kliven** (`kliv_ett`, `kliv_mellan`, `kliv_stort`): hur ofta hen tror att en
  höjning på ett, två till tre, respektive fyra steg eller mer är en bluff.

#### Beteende

- **Värdet av annans liv** (`annans_liv_vikt`): hur mycket det lockar att någon
  annan förlorar ett liv.
- **Synförsprång** (`synförsprång`): hur mycket extra en syn är värd för hen.
- **Slumpmarginal för spelvärde** (`svaj_i_spelvärde`): hur mycket slumpen som
  mest kan rubba uträkningen.
- **Avstå titt** (`avstå_titt_andel`): hur ofta hen som mest låter bli att titta på
  tärningarna.
- **Bluffkliv** (`bluffkliv`): om hen höjer så lite som möjligt eller efter vad som
  är troligt.
- **Klivvikt** (`klivvikt`): hur mycket höjningens storlek får avslöja en bluff.

#### Taktikregler

Sådant hen alltid gör i vissa lägen, utan att räkna.

## Profilernas värden

### Profil-värde: försiktighet

**Betydelse:** Hur ogärna spelaren chansar på en syn. Anges från 0 till 1, där 0 är helt orädd och 1 är helt försiktig.

**Varför den finns:** Den som synar och har fel förlorar själv ett liv. Vissa tar gärna den chansen, andra vill att det ska löna sig enligt uträkningen först. Försiktigheten är en del av hur spelaren är, och följer med även om hen byter speltaktik.

**Vad den påverkar:** Hur mycket av taktikens synförsprång spelaren får. En helt orädd spelare får hela och synar ofta, även när ett annat svar ser lite bättre ut. En helt försiktig får inget och synar bara när uträkningen säger att det är bäst. Har taktiken synförsprång=0 spelar försiktigheten ingen roll.

**Exempel:** Två spelare har samma speltaktik med synförsprång=0,3. Den helt orädda synar höjningar från 61 och uppåt, den helt försiktiga först från 63.

### Profil-värde: oförutsägbarhet

**Betydelse:** Hur mycket spelaren låter slumpen vara med och bestämma. Anges från 0 till 1, där 0 är att alltid spela likadant och 1 är så ojämnt som speltaktiken tillåter.

**Varför den finns:** Den som alltid gör samma sak i samma läge är lätt att genomskåda. Den som varierar sig är svårare att förutse, men väljer ibland ett svar som är lite sämre.

**Vad den påverkar:** Två saker, och speltaktiken avgör hur stort utslaget kan bli:

- **Vilket svar spelaren väljer.** Slumpen kan göra att hen tar ett annat svar som är nästan lika bra. Styrs av svaj_i_spelvärde.
- **Om spelaren tittar på tärningarna när hen höjer.** Ju mer oförutsägbar, desto oftare låter hen bli. Styrs av avstå_titt_andel.

**Exempel:** Tre spelare har samma speltaktik, med svaj_i_spelvärde=0,3 och avstå_titt_andel=0,5.

| Oförutsägbarhet | Synar en höjning till 63 | Tittar när hen höjer |
| --: | --: | --: |
| 0 | alltid | alltid |
| 0,5 | 93 % | 75 % |
| 1 | 69 % | 50 % |

### Profil-värde: motståndarprofilering

**Betydelse:** Hur mycket spelaren låter sin bild av en motståndare påverka svaret. Anges från 0 till 1, där 0 är att behandla alla lika.

**Varför den finns:** Den som ofta avslöjats med att bluffa är värd att syna oftare än den som brukar ha rätt. Vissa spelare lägger märke till sånt och använder det, andra spelar bara på tärningarna.

**Vad den påverkar:** Hur troligt spelaren tycker att det är att ett påstående är falskt. Bluffar motståndaren oftare än de andra vid bordet synar spelaren lägre påståenden, och bluffar hen mer sällan synar spelaren bara högre. Bilden byggs på det alla sett vid bordet och uppdateras efter varje match. Är motståndaren lätt att förutse väger bilden tyngre.

**Exempel:** Tre spelare har i övrigt samma tal. De möter en motståndare som bluffar dubbelt så ofta som bordet, och en som bluffar hälften så ofta.

| Motståndarprofilering | Synar bluffaren från | Synar den ärliga från |
| --: | --: | --: |
| 0 | 63 | 63 |
| 0,5 | 61 | 64 |
| 1 | 54 | 65 |

### Profil-värde: statistiktilltro

**Betydelse:** Hur mycket spelaren litar på tärningarnas odds i stället för på det som hänt vid bordet. Anges från 0 till 1, där 1 är bara tärningarna och 0 är bara det hen sett. Skillnaden mot motståndarprofilering är att den handlar om personen mitt emot, medan den här handlar om odds mot erfarenhet.

**Varför den finns:** Tärningarna säger hur ofta ett påstående borde vara falskt. Bordet visar hur ofta det faktiskt är det. Vissa spelare håller sig till oddsen, andra litar mer på vad de har sett.

**Vad den påverkar:** Hur troligt spelaren tycker att det är att ett påstående är falskt, och därmed vad hen synar. Den hänger ihop med motståndarprofilering, som avgör hur mycket den enskilda motståndaren räknas in i det hen sett. Är motståndarprofilering=0 spelar statistiktilltron ingen roll.

**Exempel:** Tre spelare har motståndarprofilering=0,5 och i övrigt samma tal. De möter en motståndare som bluffar dubbelt så ofta som bordet, och en som bluffar hälften så ofta.

| Statistiktilltro | Synar bluffaren från | Synar den ärliga från |
| --: | --: | --: |
| 0 | 54 | 65 |
| 0,5 | 61 | 64 |
| 1 | 63 | 63 |

### Profil-värde: förutseende

**Betydelse:** Hur mycket spelaren tänker på vad **nästa** spelare vet, innan hen skickar vidare. Anges från 0 till 1.

**Varför den finns:** Den som skickar vidare tar över ansvaret för påståendet, och förlorar liv om nästa spelare synar och det är falskt. Bara nästa spelare kan fälla det — men är hen den som satte påståendet och har tittat, vet hen om det är sant: ett falskt påstående synas då, och ett sant höjs över. Alla andra som får bägaren vet inget om påståendet. Vissa spelare tänker på det, andra inte.

**Vad den påverkar:** Värdet av att skicka vidare, men inte av att syna eller slå. Med 0 behandlas nästa spelare som alla andra. Ju högre förutseende, desto dyrare blir passet när nästa spelare är den som satte påståendet och har tittat, och desto hellre slår eller synar spelaren i stället.

**Exempel:** Nästa spelare är den som satte påståendet och har tittat. Påståendet är 54. Spelarna har i övrigt samma tal.

| Förutseende | Skicka vidare är värt (liv) | Spelaren |
| --: | --: | --- |
| 0 | −0,05 | skickar vidare |
| 0,25 | −0,14 | slår |
| 0,5 | −0,23 | slår |

### Profil-värde: minne

**Betydelse:** Hur långt tillbaka spelaren minns vad varje motståndare har avslöjats med. Anges i antal, så minne=20 betyder de 20 senaste gångerna någon synade och tärningarna visades. Utelämnas det minns spelaren hela serien.

**Varför den finns:** Folk ändrar sig. Den som bluffade mycket i början av kvällen kan spela ärligt nu. Med kort minne märker spelaren det snabbare, men har mindre att gå på och kan luras av några enstaka händelser. Med långt minne blir bilden stadigare, men trögare.

**Vad den påverkar:** Bilden av hur ofta en motståndare bluffar, och därmed när spelaren synar hen. Hur ofta motståndaren själv synar minns spelaren alltid för hela serien. Är motståndarprofilering=0 eller statistiktilltro=1 används inte bilden, och då spelar minnet ingen roll.

**Exempel:** En motståndare har avslöjats 30 gånger. Av de första 20 var 3 bluffar, av de senaste 10 var 8 det.

| minne | Spelaren har sett | Ser ut som |
| --- | --: | --- |
| hela serien | 11 bluffar av 30 (37 %) | bluffar ibland |
| 10 | 8 bluffar av 10 (80 %) | bluffar nästan jämt |

## Speltaktikernas värden

### Antagande: Justering av risken att bli synad

**Betydelse:** Hur mycket spelaren flyttar antagandet om hur ofta **nästa spelare** synar påståendet. Nyckeln i taktikfilen heter `synrisk_justering` och anges från −1 till 1. Noll betyder att spelaren räknar med tärningarna: ett påstående synas lika ofta som det är falskt. −1 betyder att ingen någonsin synar, och 1 att fler synar — men aldrig säkert.

Talet gäller alltså en spelare, den som sitter efter. Skickar spelaren vidare tar nästa spelare över ansvaret för påståendet, och då är det hen som betalar om någon längre fram synar. Därför spelar det ingen roll hur många som sitter vid bordet: bara nästa spelare kan fälla påståendet.

**Varför den finns:** Den som skickar vidare eller slår får stå för ett påstående, men förlorar bara liv om nästa spelare synar. Spelaren måste därför gissa hur ofta hen gör det. Tärningarna ger en utgångspunkt: ett påstående som oftast är falskt synas oftare än ett som oftast är sant, för synaren tjänar på det. Justeringen är spelarens egen tro om bordet — inte en mätning av tidigare matcher.

Det lägsta påståendet, 31, kan tärningarna aldrig visa mindre än, och då är risken alltid noll. Meier ligger i andra ändan: nästan varje slag under det, alltså synas det hur som helst, och där gör justeringen nästan ingen skillnad.

**Vad den påverkar:** Värdet av att skicka vidare och av att slå, men inte värdet av att syna. Ju högre risk spelaren räknar med, desto farligare blir det att stå för ett högt påstående, och desto hellre synar hen själv. För låga påståenden är det tvärtom: de är oftast sanna, så där är det bra att bli synad.

**Exempel:** Tre spelare har samma tal utom justeringen. Påståendet är 62, som tärningarna når i 46 fall av 100, alltså är falskt i 54.

| Justering | Skicka vidare är värt (liv) | Syna är värt (liv) | Spelaren |
| --: | --: | --: | --- |
| −0,54 | −0,07 | −0,09 | skickar vidare |
| −0,30 | −0,11 | −0,09 | synar |
| 0 | −0,16 | −0,09 | synar |

### Antagande: bluff_oppning

**Betydelse:** Hur ofta spelaren räknar med att omgångens första påstående är en bluff. Nyckeln i taktikfilen heter `bluff_oppning` och anges från 0 till 1, där 0 är att alltid tro på öppningen.

**Varför den finns:** Den som öppnar behöver inte höja över någon, och kan alltid säga sanningen. En bluff där är alltså frivillig. Därför säger tärningarnas odds inget om öppningen, och spelaren behöver ett eget antagande.

**Vad den påverkar:** Bara hur spelaren svarar på en öppning. Med ett lågt tal skickar hen oftast vidare. Ju högre talet är, desto mindre tror hen på öppningen, och till slut synar hen den.

**Exempel:** Tre spelare har i övrigt samma tal. Någon öppnar med 66.

| bluff_oppning | Skicka vidare är värt (liv) | Syna är värt (liv) | Spelaren |
| --: | --: | --: | --- |
| 0 | 0,46 | −1,02 | skickar vidare |
| 0,3 | 0,08 | −0,52 | skickar vidare |
| 0,7 | −0,42 | 0,14 | synar |

### Antagande: Kliven

**Betydelse:** Hur ofta spelaren tror att en höjning är en bluff, beroende på hur
stor den är. `kliv_ett` gäller ett steg, `kliv_mellan` två till tre steg och
`kliv_stort` fyra steg eller mer. Alla anges från 0 till 1.

**Varför de finns:** Den som måste bluffa höjer ofta så lite som möjligt, för låga
påståenden synas mer sällan. En liten höjning kan därför vara misstänkt, medan en
stor oftare är sann. Kurvan är spelarens tro om hur det ligger till vid bordet,
inte en regel för hur hen själv höjer.

**Vad de påverkar:** Ingenting i sig. De vägs in genom `klivvikt`, som är ett
beteende: med `klivvikt` 0 används kurvan inte. De används heller inte när någon
öppnar, för då finns inget att höja över.

### Beteende-attribut: Värdet av annans liv

**Betydelse:** Vad någon annans liv är värt i förhållande till ett eget. Nyckeln i taktikfilen heter `annans_liv_vikt`.

**Varför den finns:** I Meier är det bara dina egna liv som håller dig kvar i matchen. Att någon annan förlorar ett liv är bra för dig, men sällan lika viktigt som att behålla ditt eget. Talet säger hur mycket det är värt: 0,5 betyder hälften av ett eget liv, 1 betyder lika mycket.

**Vad den påverkar:** Spelaren väger hela tiden vad hen kan vinna mot vad hen kan förlora. Ju högre Värdet av annans liv är, desto mer lockar det att ta ett liv av någon annan, dvs desto lägre påståenden synar spelaren. Med ett lågt tal skickar hen oftare vidare.

**Exempel:** En spelare har Värdet av annans liv=0,5 och synar, med sina övriga tal, höjningar från 62 och uppåt. Med 1 i stället skulle hen syna redan från till exempel 61.

### Beteende-attribut: synförsprång

**Betydelse:** Hur mycket extra en syn som mest kan vara värd jämfört med att slå och skicka vidare, när spelaren jämför sina möjliga svar. Mäts i liv, så synförsprång=0,1 ger synen upp till en tiondels liv extra i värde.

**Varför den finns:** Vissa spelare synar gärna, andra drar sig för det, även när de räknar likadant. Synförsprånget är den skillnaden. Med 0 följer spelaren bara uträkningen, och ju högre talet är, desto mer synar hen även när ett annat svar egentligen ser lite bättre ut.

**Vad den påverkar:** Spelaren räknar ut vad det är värt att syna, skicka vidare eller slå, och väljer det som är värt mest. Försprånget läggs till synens värde före jämförelsen. Hur mycket av det spelaren får beror på försiktigheten i profilen: en helt orädd spelare får hela, en helt försiktig får inget. Ju större försprång, desto lägre påståenden synar spelaren.

**Exempel:** Tre spelare har synförsprång=0,3 och i övrigt samma tal, men olika försiktighet.

| Försiktighet | Försprånget blir | Synar höjningar från |
| --: | --: | --: |
| 0,2 | 0,24 | 61 |
| 0,5 | 0,15 | 62 |
| 0,9 | 0,03 | 63 |

Helt utan försprång skulle de syna först från 63.

### Beteende-attribut: Slumpmarginal för spelvärde

**Betydelse:** Hur mycket slumpen som mest får rubba spelarens uträkning. Mäts i liv, så med en slumpmarginal på 0,3 kan ett svar se upp till 0,3 liv bättre eller sämre ut än det är. Nyckeln i taktikfilen heter `svaj_i_spelvärde`.

**Varför den finns:** En spelare som alltid följer uträkningen gör samma sak varje gång i samma läge, och då är hen lätt att genomskåda. Slumpmarginalen gör att hen ibland väljer ett annat svar som är nästan lika bra.

**Vad den påverkar:** Varje gång spelaren ska svara på ett påstående rubbas värdena lite av slumpen innan hen väljer. Hur mycket beror på oförutsägbarheten i profilen: en helt förutsägbar spelare får ingen marginal, en helt oförutsägbar får hela. När två svar är nästan lika bra kan marginalen avgöra. När ett svar är klart bäst ändrar det sällan något.

**Exempel:** Tre spelare har en slumpmarginal på 0,3 och i övrigt samma tal, men olika oförutsägbarhet. Någon har höjt till 62, där inget svar är klart bäst: synen är värd −0,09 liv med försprånget inräknat, att skicka vidare −0,16 och att slå −0,21. Skillnaden mellan de två bästa är sex hundradelar, alltså långt mindre än marginalen.

| Oförutsägbarhet | Synar | Skickar vidare | Slår |
| --: | --: | --: | --: |
| 0 | alltid | aldrig | aldrig |
| 0,2 | 88 % | 12 % | aldrig |
| 0,5 | 61 % | 27 % | 12 % |

Vid 66 är synen klart bäst, och då synar alla tre varje gång.

### Beteende-attribut: avstå_titt_andel

**Betydelse:** Hur stor chansen som mest är att spelaren slår om och påstår något utan att titta på tärningarna. Anges från 0 till 1, så avstå_titt_andel=0,5 betyder högst varannan gång.

**Varför den finns:** Den som tittar vet vad hen har, och kan avslöja sig genom det hen säger. Den som låter bli att titta har inget att avslöja, men måste chansa. Vissa spelare gör det ibland för att vara svårare att genomskåda.

**Vad den påverkar:** Varje gång spelaren ska höja slår hen om tärningarna, och slumpen avgör om hen tittar innan hen säger något. Chansen beror också på oförutsägbarheten i profilen: en helt förutsägbar spelare tittar alltid, en helt oförutsägbar avstår så ofta som avstå_titt_andel säger. Den som öppnar en omgång har redan sett tärningarna och väljer inget.

**Exempel:** Tre spelare har avstå_titt_andel=0,5, men olika oförutsägbarhet.

| Oförutsägbarhet | Avstår från att titta |
| --: | --: |
| 0 | aldrig |
| 0,2 | 1 gång av 10 |
| 0,5 | 1 gång av 4 |

### Beteende-attribut: bluffkliv

**Betydelse:** Hur spelaren höjer när hen måste bluffa. Det är inget tal utan ett val mellan två sätt: minsta eller tärning.

**Varför den finns:** Den som slår måste höja, även när tärningarna inte räcker till. Den billigaste bluffen är att höja så lite som möjligt, för låga påståenden synas mer sällan. Men då kan de andra ana att små höjningar är bluffar. Den som i stället höjer efter vad som är statistiskt troligt är svårare att genomskåda, men riskerar oftare att bli synad.

**Vad den påverkar:** Vad spelaren säger när hen måste bluffa, eller när hen höjer utan att titta. Med minsta tar hen alltid minsta möjliga steg. Med tärning väljer hen slumpmässigt ett högre påstående, där vanliga slag väljs oftare än ovanliga. Räcker tärningarna till säger spelaren alltid vad de visar, oavsett bluffkliv.

**Exempel:** Två spelare måste höja över 61, men tärningarna visar bara 43.

| bluffkliv | Spelaren säger |
| --- | --- |
| minsta | alltid 62 |
| tärning | 62 (10 %), 63–65 (47 %), ett par (37 %) eller Meier (6 %) |

### Beteende-attribut: klivvikt

**Betydelse:** Hur mycket storleken på en höjning får säga om den är en bluff.
Anges från 0 till 1, och med 0 används kliven inte.

**Varför den finns:** Vissa spelare lägger märke till hur mycket en motståndare
höjer, andra inte.

**Vad den påverkar:** Hur troligt spelaren tycker att en höjning är falsk, och
därmed vad hen synar. Den är motsatsen till `bluffkliv`: den flaggan styr hur
spelaren själv höjer, `klivvikt` hur hen ser på andras höjningar.

**Exempel:** En spelare har klivvikt=0,3, kliv_ett=0,8, kliv_mellan=0,5 och kliv_stort=0,2. Någon höjer till 63.

| Höjning till 63 | Steg | Tror att det är falskt | Spelaren |
| --- | --: | --: | --- |
| från 62 | 1 | 65 % | synar |
| från 54 | 3 | 56 % | synar |
| från 52 | 5 | 47 % | skickar vidare |

Med klivvikt=0 tror spelaren 58 % oavsett höjningens storlek, och synar alla tre.

### Taktikregler i filen

**Betydelse:** Fasta regler som går före uträkningen, på formen ”om det här gäller, gör så här”. Spelaren läser dem uppifrån och ner, och den första som stämmer avgör. Stämmer ingen räknar hen som vanligt.

**Varför de finns:** Vissa saker är enklare att säga rakt ut än att räkna fram. Ibland vet spelaren till exempel om det egna påståendet är sant, men uträkningen går bara på tärningarnas odds.

**Vad de påverkar:** Om spelaren synar, skickar vidare eller slår. När en regel gäller spelar varken slumpen eller de andra talen någon roll för det valet. En regel kan bara använda det spelaren vet, till exempel påståendet, hur många liv hen har kvar och hur många som sitter efter. Den kan aldrig använda dolda tärningar.

**Exempel:** Tre exempel på regler.

| Om | Gör | Utan regeln |
| --- | --- | --- |
| jag sa påståendet och vet att det är falskt | syna | kan höja vidare, fast synen är riskfri |
| jag sa påståendet och vet att det är sant | slå | kan syna sig själv och förlora ett liv |
| påståendet är Meier | skicka vidare | synar oftast |
