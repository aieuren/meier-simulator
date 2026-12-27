# Om meier-simulatorn – vad det här är

En kort genomgång för dig som är nyfiken på vad denna Meier-simulator är. Inga
formler, ingen installation. Bara vad simulatorn är till för och hur upplägget
är för de simulerade spelarna.

Vill du köra igång själv: se [README](../README.md). Vill du ha hela tekniska
modellen: se [agent-model.md](agent-model.md).

---

## Vad är det här?

Ett antal virtuella spelare spelar det svenska tärningsspelet Meier mot varandra.
Fyra av dem kan drivas av en LLM; Axel spelar alltid en fast räkneregel.
Du kan sitta bredvid och titta, mata in ett tärningsslag själv och se vad en
spelare skulle svara, eller låta dem spela hundratals matcher i följd och sedan
ställa frågor om materialet.

- **Sex spelare med var sin profil.** Profilen har sex värden. Fem mäts mellan 0
  och 1:
  - hur försiktig spelaren är
  - hur mycket den räknar på sannolikheter
  - hur mycket den varierar sitt spel
  - hur mycket den bedömer motståndarna
  - hur mycket den tänker på dem som sitter efter.

  Det sjätte är minnet, som anges i antal avslöjanden.
- **Spelarna bedömer varandra.** Alla håller reda på hur de andra synar, hur
  ofta de bluffar och hur lätta de är att genomskåda. Bedömningen är byggd på vad
  alla spelare kan se och höra under spelet. Den styr de egna dragen bara hos den
  som har en vikt över noll.
  Bedömningarna görs om en gång per match, när matchen är slut, och följer med
  till nästa match vid samma bord.
- **LLM:er kan användas.** Antingen görs dragen av en fast taktik eller så görs
  de av en LLM. Detsamma om en LLM ska tolka motståndarna eller om en formel gör
  det. Alla fyra kombinationerna går att köra, så dragen och bedömningen kan
  jämföras var för sig.
- **Serier, inte enstaka matcher.** En match är mest slump. Hundratals matcher
  säger något om spelstilarna och förmågan att göra bra bedömningar av andra. I
  en serie kan spelarna "lära känna" varandra över tid.
- **Allt sparas och går att fråga.** Varje matchserie loggas och sparas. Ur
  loggen byggs analystabeller, och du kan ställa frågor om dem på svenska i
  webbappen och få svar med siffror och diagram.
- **Ett laboratorium, inte en tävling.** Vi försöker inte hitta den bästa
  strategin. Vi bygger en *maskin för att förstå Meier*: en som går att köra,
  går att upprepa och går att fråga. Vad den visar är en senare fråga.

Resten av dokumentet tar sakerna i tur och ordning: spelet, spelarna, hur en
spelare tänker, vad bedömningen går ut på, och vad du kan göra i webbappen.

---

## Spelet

Två tärningar i en bägare med lock. Tärningarna läses som ett tal med den
högsta först: 2 och 5 blir 52. 21 kallas Meier och är högst. Sedan
faller ordningen, och par slår singlar – 44 slår alltså 65.

> **Hög och låg.** Ett påstående kallas **högt** när det står högt i
> ordningen, alltså nära Meier, och **lågt** när det står långt ner, nära 31.
> Ett högt påstående är svårare att få, och därför mer värt. Ordet har samma
> riktning som i "högst" ovan: 21 är det högsta av alla. Ett högre påstående
> är alltid ett starkare påstående, och 64 är högre än 63.
>
> Det gör att ett högt påstående är lättare att syna. Tärningarna når sällan
> upp till det. Ett lågt påstående är tvärtom lätt att slå över, men svårt att
> få synat.

En omgång går från första påståendet till dess att någon synar, eller till
dess att ett Meier-påstående gått ett helt varv och den som satte det valt att
slå om i stället för att syna. Bara synen kostar liv; Meier-varvet kostar
påståendet, och samme spelare börjar om.
En match är många omgångar i följd. Varje spelare har tre liv, och den som
mist sina liv är ute. Sist kvar vinner matchen. Tre är standard; antalet går att
ändra per serie.

Simulatorn har en gräns som inte finns i reglerna: tre Meier-omgångar i rad,
utan att något liv förlorats, avbryter matchen. Vid ett riktigt bord tar
tålamodet slut och någon synar till sist; två maskiner kan i stället låta
bägaren gå varv efter varv utan att något står på spel. Avbrottet står som en
egen rad i loggen och räknas för sig i statistiken. Ingen vinner en avbruten
match.

Den fullständiga regeltexten står i
[`docs/regler/meier-regler.md`](regler/meier-regler.md).

### Tärningarna är inte kubiska

Tärningarna är avlånga. Ändytorna (1 och 2) är kvadratiska, långytorna
(3–6) är längre. Längden är ungefär 1,3 gånger bredden.

Chansen för en sida följer sidans rymdvinkel från tärningens masscentrum. Det
är den vanligaste modellen för en kropp som kastas på måfå: en yta som ligger
längre bort från centrum täcker en mindre vinkel och blir mindre sannolik.

Ändytorna ligger längst ut och blir därför ovanligare än man kanske tror. Med
längden 1,3 mot bredden 1,0 blir en långsida 1,56 gånger så sannolik som en
ändyta — inte 1,3, som man får om man bara jämför areorna. Det är den
fördelning maskinen slår med.

Tabellen visar sannolikheten för varje utfall, och hur stor chansen är att slå
utfallet eller högre. Den sista kolumnen är samma sak för en vanlig kub, så att
det går att se vad formen gör.

| Utfall | Exakt utfall | Utfallet eller högre | Vanlig kub, eller högre |
|---|---:|---:|---:|
| 21 (Meier) | 2,9 % | 2,9 % | 5,6 % |
| 11 | 1,5 % | 4,4 % | 8,3 % |
| 22 | 1,5 % | 5,9 % | 11,1 % |
| 33 | 3,6 % | 9,5 % | 13,9 % |
| 44 | 3,6 % | 13,1 % | 16,7 % |
| 55 | 3,6 % | 16,6 % | 19,4 % |
| 66 | 3,6 % | 20,2 % | 22,2 % |
| 65 | 7,2 % | 27,4 % | 27,8 % |
| 64 | 7,2 % | 34,6 % | 33,3 % |
| 63 | 7,2 % | 41,7 % | 38,9 % |
| 62 | 4,6 % | 46,3 % | 44,4 % |
| 61 | 4,6 % | 50,9 % | 50,0 % |
| 54 | 7,2 % | 58,1 % | 55,6 % |
| 53 | 7,2 % | 65,3 % | 61,1 % |
| 52 | 4,6 % | 69,9 % | 66,7 % |
| 51 | 4,6 % | 74,5 % | 72,2 % |
| 43 | 7,2 % | 81,6 % | 77,8 % |
| 42 | 4,6 % | 86,2 % | 83,3 % |
| 41 | 4,6 % | 90,8 % | 88,9 % |
| 32 | 4,6 % | 95,4 % | 94,4 % |
| 31 | 4,6 % | 100,0 % | 100,0 % |

Mellan kolumnerna syns vad formen gör. Meier och 11 blir ovanligare än vid en
kub, medan utfall där båda tärningarna är 3–6 blir vanligare.

Kolumnen Utfallet eller högre är den som liknar spelet mest. Den säger hur ofta
tärningarna når upp till ett påstående, och det är just det en syn avgör – men
omvänt: påståendet håller när tärningarna visar påståendet eller högre, och då
förlorar den som synade. Synaren vinner när tärningarna visar lägre.

---

## Spelarna

Spelarens egen profil sitter i fyra parametrar, inte i namnet. Varje parameter
går från 0 till 1.

- `caution` – försiktighet: hur gärna spelaren undviker risk. Hög försiktighet
  ger färre synar
- `statistics_trust` – statistiktilltro: hur mycket spelaren litar på
  tärningarna framför bordets bild
- `unpredictability` – oförutsägbarhet: hur mycket spelaren varierar sitt spel
  för att vara svår att genomskåda
- `opponent_profiling` – motståndarprofilering: hur mycket spelaren låter information om andras
  tidigare spel styra

Bluffandet är ingen parameter. I Meier måste den som slår alltid höja över det
som står, och då blir en del påståenden bluffar vad spelaren än vill. Bluffen är
ett nödvändigt ont i spelet, inte en egenskap att skruva på.

| Spelare | försiktighet | statistik | oförutsägbarhet | bedömning | LLM | Profil |
|---|---:|---:|---:|---:|---|---|
| **Axel** | 0,50 | 0,50 | 0,20 | 0,00 | nej | Grundtaktik. Referens utan LLM. |
| **Berit** | 0,50 | 0,50 | 0,20 | 0,00 | ja | Samma taktik som Axel, men med LLM. |
| **Cecilia** | 0,80 | 0,50 | 0,20 | 0,50 | ja | Lyfter försiktigheten. |
| **David** | 0,50 | 0,20 | 0,20 | 0,80 | ja | Läser bordet: låg statistiktilltro, hög profilering. |
| **Elsa** | 0,50 | 0,50 | 0,80 | 0,50 | ja | Lyfter oförutsägbarheten. |
| **Filip** | 0,502 | 0,479 | 0,318 | 0,42 | ja | Egen taktik, beräknande. |
| **Görel** | 0,4964 | 0,4842 | 0,3942 | 0,4028 | ja | Filips speltaktik. |
| **Helge** | 0,35 | 0,40 | 0,10 | 0,05 | ja | Beräknande. Talen kommer ur en simuleringsstudie. |
| **Inga** | 0,35 | 0,40 | 0,10 | 0,05 | ja | Helges tal, men taktiken lägger bluffen där en ärlig höjning skulle ligga. |
| **Johan** | 0,50 | 0,20 | 0,20 | 0,80 | ja | Davids tal och taktik, men minnet sträcker sig bara över de senaste avslöjandena. |
| **Slumpen 1** | 0,50 | 0,50 | 0,50 | 0,50 | ja | Slumpspelare. Allt dras om vid spel. |
| **Slumpen 2** | 0,50 | 0,50 | 0,50 | 0,50 | ja | Slumpspelare. Allt dras om vid spel. |
| **Slumpen 3** | 0,50 | 0,50 | 0,50 | 0,50 | ja | Slumpspelare. Allt dras om vid spel. |
| **Slumpen 4** | 0,50 | 0,50 | 0,50 | 0,50 | ja | Slumpspelare. Allt dras om vid spel. |

Tabellen visar de fyra andelarna. De två sista profilvärdena står inte i den:
förutseende och minne, som följer med personen även när hen byter speltaktik.
Alla har förutseende 0,0, och alla minns hela serien utom Johan.

Slumpspelarnas rad är en mall, inte en profil: talen och taktiken dras om
varje gång de spelar. En match drar nytt varje gång; en serie drar en gång i
början och behåller värdena hela serien. De är inte med när appen startar — de
klickas i i fliken Spelarna.

Upplägget är två baslinjer, tre varianter och en sammansättning. Axel är referensen: han har ingen
LLM utan spelar en fast räkneregel, och han använder ingen bild av motståndarna.
Berit har exakt samma parametrar som Axel. Skillnaden mellan dem är bara
beslutsmotorn, regler mot LLM. Varje spelare har sin egen profil, även när talen
sammanfaller med en annans: profilen hör till rollen, inte till siffrorna.
Cecilia, David och Elsa skiljer sig från baslinjen i en dimension var, och
alla tre använder en motståndarbild. David väger den tyngst (0,8 mot 0,5), för
hans statistiktilltro är 0,2 och de andras 0,5. Profileringen biter bara genom
statistiktilltron: ju mer spelaren litar på tärningarna, desto mindre hörs
bilden.

Kravet på Axel är att taktiken inte innehåller någon LLM. Han lär sig
inget om motståndarna under matchens gång och anpassar sig inte efter dem.
Däremot behöver hans enskilda drag inte vara reproducerbara ner på slumpnivå.

Han är byggd för att vara tillräckligt bra, inte optimerad. Hans uppsättning
kallas grundtaktik.


Tre begrepp:

| Begrepp | Vad det är |
|---|---|
| **Egen profil** | Spelarens egna fyra parametrar. Känd för spelaren själv. |
| **Motståndarprofil** | Spelarens gissning om en annan spelares benägenhet att syna och att bluffa, och hur förutsägbar hen är. Byggd enbart på offentligt beteende. |
| **Motståndartyp** | Kort etikett som sammanfattar hur motståndaren spelar, till exempel "bluffbenägen". En speltyp, inte spelarens egna parametrar. |

Spelaren känner aldrig en motståndares verkliga parametrar. Den gissar, och
gissningen kan vara fel. Det är skillnaden mellan profil och motståndarprofil.

Det som bedöms är speltypen: hur spelaren spelar vid bordet. Något om vem
spelaren är finns inte i spelmodellen.

---

## Hur en spelare tänker

### Spelaren ser inte allt

En spelare vet bara tre saker: sina egna tärningar, vad som sagts högt, och vad
som hänt tidigare vid bordet. Den vet inte vad motståndaren har i bägaren.
Allt den tror om andra är en gissning byggd på offentligt beteende.

Att tärningarna är dolda är det som gör en bluff möjlig att komma undan med.
Att man måste höja över det som står är det som gör den nödvändig. Två olika
saker, och båda behövs.

### LLM:en väljer draget

LLM:en bestämmer draget när den är på. Den väljer fritt bland de lagliga
alternativen, men den kan aldrig bryta mot reglerna: koden räknar upp vad som är
tillåtet i läget och LLM:en väljer inom den listan. Med LLM:en av gör en fast
räkneregel samma val, efter spelarens profil.

### Bluffen börjar med tvånget att höja

Grunden till bluffandet i Meier är inte psykologi. Den är regeln att varje nytt
påstående måste vara högre än det förra. Tärningarna bryr sig inte om den
regeln.

Står bordet på 63 måste du säga 64 eller högre, vad dina tärningar än visar.
Visar de 41 finns inget ärligt påstående kvar. Du säger något högre än
tärningarna, alltså bluffar. Samma sak om tärningarna visar exakt 63: påståendet
måste vara strikt högre, så din egen nivå duger inte som svar.

Ju högre bordet står, desto oftare händer det. Tabellen visar hur ofta dina
tärningar inte räcker till, alltså hur ofta du tvingas bluffa:

| Bordet står på | Du tvingas bluffa |
|---|---:|
| 43 | 26 % |
| 52 | 35 % |
| 63 | 65 % |
| 66 | 83 % |

Vid Meier finns inget högre påstående, så där kan ingen slå. Bägaren går tillbaka
och den som satte påståendet måste slå om, och då börjar en ny omgång.

Det är därför bluffen finns. Sedan kan man välja hur man bluffar: var man lägger
sig, hur ofta man tar chansen och vad man försöker få motståndaren att tro. Det
kommer ovanpå grunden.

Storleken på höjningen är ett sådant val, och det är lätt att välja fel. Den som
måste bluffa tar helst minsta klivet, för det kostar minst. Den som säger
sanningen hoppar till sina tärningar, för det är sant. Då blir storleken själv
ett tecken: ett kliv betyder bluff, ett stort hopp betyder sanning.

Simulatorn låter taktiken välja väg, och valet står i taktikfilen som
`bluffkliv`. En taktik kan säga att en tvingad bluff läggs som minsta klivet,
alltså den billigaste lögnen, och då avslöjar storleken handen. En annan kan
säga att bluffen dras ur tärningarnas egen fördelning, alltså samma fördelning
som en ärlig höjning har, och då går de två inte att skilja på storleken. Den
ärliga säger alltid vad tärningarna visar: det är bluffen som ska se ut som den.

Att dölja klivet är inte gratis. Ett högre falskt påstående synas oftare, så
den som drar ur tärningarnas fördelning betalar med fler liv när bluffen går
hem. Den som tar minsta klivet betalar i stället med att bli genomskådad.

Klivet syns, och det är hela poängen: bordet ser både påståendet och vad som
stod innan. En förutsägbar spelare bjuder därför in de andra att genomskåda
handen på klivet, medan en oförutsägbar gör det svårare. Om spelarna får använda
det de ser styrs det av fyra tal i taktiken. Står de på noll spelar bordet som
förut.

### Vad ett påstående kostar

Varje beslut är en avvägning mellan två saker: chansen att slippa bli synad och
vad det kostar om du blir synad.

Påstår du det tärningarna visar, eller lägre, och blir synad, vinner du
omgången. Tärningarna visar då minst påståendet, så synaren förlorar. Påstår du
högre och blir synad, förlorar du ett liv. Meier kostar dubbelt: två liv går
förlorade om påståendet är Meier, eller om tärningarna visar Meier när någon
synar. En avslöjad bluff kostar dig alltså ett liv, och två när Meier är med i
bilden. Det du kan vinna med den är att motståndaren inte synar.

Så vad köper en bluff? Att motståndaren får ett svårare beslut. Hen måste
antingen syna ett påstående hen misstror, eller slå om bägaren till något ännu
högre – och då ta över risken själv. En bluff är inte värd mer än sanningen. Den
flyttar risken över till motståndaren, och den lönar sig bara när motståndaren
hellre avstår från att syna än tar den chansen.

Bluffen är alltså sällan ett fritt val. Står bordet redan högt kan dina tärningar
ligga under, och då finns inget sant påstående kvar att säga. Att höja är det
enda lagliga draget, och höjningen blir en bluff vare sig du vill eller inte.
Valet finns bara vid omgångens början och när bordet står lågt. Då är tre
påståenden lagliga: det tärningarna visar, ett lägre och ett högre. Bara det
första är sant. Ett lägre påstående är svårt att syna, för tärningarna slår det,
och ett högre är en bluff. Vilket av dem du väljer är det som skiljer spelarna
åt.

### Två slags höjningar

När spelaren har sett sina tärningar och bluffar över det hen såg, är ett högre
påstående alltid dyrare att bli synad på. En syn på 66 är billigare för
motståndaren än en syn på 51, eftersom tärningarna då oftare är lägre än
påståendet. Att höja långt ökar alltså risken att åka dit.

När spelaren i stället slår finns ingen sann nivå att lägga sig strax över,
och kalkylen är en annan. Ett lågt påstående är lätt för nästa spelare att slå
över, men svårt att få synat. Ett högt påstående sätter press och synas
oftare. Spelaren får titta på sina nya tärningar innan den påstår. Väljer den
bort titten vet den inget om utfallet.

Vem väger det ena mot det andra? LLM:en, när den är på. Koden räknar bara upp
vilka påståenden som är lagliga i läget, och LLM:en väljer bland dem.
Den får spelets ekonomi beskriven i ord – att ett påstående under tärningarna är
säkert och ett över är en bluff – men ingen färdig formel. Med LLM:en av gör en
fast räkneregel samma avvägning.

Repliken däremot skrivs inte av LLM:en. Den byggs i koden ur draget, så att en
spelare aldrig säger något annat än det hen faktiskt gjorde.

Axel är undantaget. Han har ingen LLM utan spelar en fast räkneregel, och hans
speltaktik beskrivs i detalj längre fram.

Räkneregeln tar aldrig över åt en LLM. Svarar LLM:en inte efter sina omförsök
avbryts matchen. Skälet är att simulatorn ska mäta LLM:ens spel: en tyst
återgång till räkneregeln skulle se ut som ett LLM-svar men vara något annat.

### Hur spelaren bluffar

Tvånget att höja gäller alla lika. Bluffen är därför ingen ratt man skruvar på
— den följer av spelet.

Här går spelarna isär. **Axel**, den fasta räkneregeln, bluffar aldrig
frivilligt: han säger vad tärningarna visar och bluffar bara när regeln tvingar
honom. **Berit, Cecilia, David, Elsa, Filip, Görel, Helge, Inga och Johan**, som kan styras av en LLM, får välja själva
och kan lägga sig var de vill i ordningen: under tärningarna, på dem eller över
dem. Med LLM:en av spelar de efter samma regel som Axel, med sina egna profiler.
Räkneregeln lägger sig aldrig under tärningarna. Den säger det tärningarna visar
eller höjer över det.

Det som skiljer profilerna åt är hur de hanterar tvånget. En försiktig spelare
synar mer sällan, vilket gör att en bluff oftare får stå. En oförutsägbar spelare
tar ibland ett större kliv än nödvändigt, så att motståndaren inte kan
genomskåda mönstret. Ingen av dem har en inställning som heter "bluffa mer".
Parametrarna säger hur spelaren brukar göra, inte vilket drag som är bäst i
läget.

### Vad bedömningen går ut på

En spelare som inte använder bilden spelar som om alla motståndare var lika. Hon
synar lika ofta mot en som alltid bluffar som mot en som aldrig gör det, och
förlorar liv i onödan.

Därför håller spelarna reda på de andra: hur ofta de synar, hur ofta de bluffar,
och om de går att genomskåda. Det är en gissning, inte ett facit. Axel och Berit
har motståndarprofileringen noll: de bedömer, men bilden når aldrig deras drag.

Gissningen styr spelarens egna drag. Tror hen att motståndaren bluffar synar hen
oftare. Tror hen att motståndaren är lätt att genomskåda höjer hen hellre än
skickar vidare.
Utan bedömning finns bara en fast regel, och då spelar alla likadant mot alla.

### Det som bedöms är speltyp, inte spelarens parametrar

Bilden säger hur motståndaren spelar vid bordet, inte vem motståndaren är. En
speltyp syns och ändras när spelet ändras. Parametrarna syns inte, och de
finns inte i spelmodellen.

### Hur bedömningen går till

Allt som händer vid bordet är offentligt. Alla ser vem som sa vad och vem som
svarade hur. När ett påstående synas lyfts locket och tärningarna blir kända för
alla. Det är därifrån kunskapen kommer: en syn är ett facit.

Sekreteraren räknar ihop vad som hänt, utan att tolka: påståenden av varje sort,
avslöjanden, hur många av dem som var bluffar, och hur spelaren svarat.

Bedömaren gör om räkningen till en bild: hur ofta motståndaren synar och bluffar,
hur förutsägbar hen är, en kort etikett för speltypen, och ett mått på hur säker
bilden är.

Med LLM:en påslagen gör LLM:en bedömningen. Med den avstängd gör en fast formel
samma sak ur samma räkning. Modellen ser aldrig dolda tärningar, så
uppgiften är densamma; bara sättet att lösa den skiljer.

Hur säker bilden får bli sätts av hur många synar som avgjorts vid bordet – alla
spelares, inte bara motståndarens. Det är den ärligaste måttstocken på vad bordet
faktiskt vet, för varje syn är ett facit som avslöjat en dold tärning för alla.
En LLM är gärna tvärsäker på tunt underlag, och en bild byggd på en enda
syn ska inte styra som en byggd på många. I en serie räknas matcherna ihop,
eftersom bordet minns mellan dem.

| Synar som avgjorts vid bordet | Hur mycket bilden får väga |
|---|---:|
| 0 | ingenting |
| 1 | en fjärdedel |
| 3 | hälften |
| 9 | tre fjärdedelar |

### Bedömningen sker efter matchen

Spelaren bedömer inte sina motståndare mitt i ett parti. Under matchen spelar hen
på den bild hen redan har. Först när matchen är slut går hen igenom vad som hänt
och justerar.

En bild per match är grov nog i sig, och ett enda parti kan inte vända en
uppfattning.

### Minnet hör till serien

Spelarna sitter kvar vid samma bord hela kvällen, och bilden följer med mellan
matcherna.

Första matchen i en serie spelas därför utan bilder. Då finns bara spelarens
utgångsvärde, och ju fler matcher som spelas, desto mindre väger det.

Eftersom matcherna hänger ihop jämförs serier, inte enskilda matcher.

### Utgångsvärdet

Innan någon avslöjats behöver spelaren en bild av hur ofta ett påstående håller.

Tärningarna ger svaret. En hand når 31 alltid och Meier nästan aldrig, så ett
påstående på 31 är nästan alltid sant och ett på Meier nästan alltid falskt. Det
är ett faktum om reglerna, och det är den enda bild som inte är en gissning om
hur motståndaren väljer nivå.

Bilden är alltså inte platt över nivåerna. Den var det tidigare — fyra av tio
överallt — och det var fel åt båda hållen: för godtrogen på höga påståenden, där
tärningarna säger nio av tio, och för misstänksam på låga, där påståendet nästan
alltid håller.

Vad tärningarna inte kan säga är hur en spelare väljer nivå: om hen höjer ett
steg eller flera, om hen säger mindre än hen vet, om hen bluffar frivilligt. Det
är beteende, och det lärs vid bordet. Varje syn som avslöjar ett påstående bokförs
på sin nivå, och tärningarna väger som fyra avslöjanden. Efterhand tar bordets
egna erfarenheter över, nivå för nivå.

### Talen är absoluta och syns

Bilden säger vad spelaren gjort i klartext: bluffade i sju av tio avslöjade
påståenden, synade i tre av tio svar. Sju av tio betyder sju av tio, inte "som
bordet".

Talen syns i webbappen och i loggen. Etiketten är en sammanfattning, talen är
underlaget.

Finns inget underlag sägs det rakt ut: värdet är okänt, vilket inte är samma sak
som noll eller hälften.

### Förutsägbarhet är en egen storhet

En ärlig spelare kan vara lätt att genomskåda, och en bluffare kan vara omöjlig
att förutse.
Därför står förutsägbarheten som ett eget fält.

Måttet är hur jämnt spelaren fördelar sina svar mellan slå, skicka och syna. Den
som alltid synar går att genomskåda, den som väljer jämnt mellan alla tre går
inte. Det
fångar variation, inte om variationen är klok. Är underlaget för tunt är
förutsägbarheten okänd.

Förutsägbarheten avgör hur mycket av bilden som får användas: en spelare som
byter spel hela tiden går inte att genomskåda, hur skicklig bedömaren än är.

### Vad som räknas som ett påstående

Alla påståenden räknas, men hålls isär efter hur de kom till:

- efter att spelaren slagit själv och tittat
- efter att spelaren slagit själv utan att titta
- skickat vidare: spelaren fick bägaren och skickade den vidare utan att titta
- efter ett fullt varv, när spelaren väljer att höja

De fyra är lika mycket påståenden speltekniskt. Den som skickar vidare bär till
och med risken, för det är den som sist sa påståendet, eller skickade vidare
det, som förlorar livet när påståendet fälls.

Sekreteraren räknar varje sort för sig, och bedömaren får alla räkningarna. Hur
mycket varje sort väger är en tolkning, och den hör till bedömaren.

### Full omgång utan syn

När bägaren gått ett helt varv utan syn får den som satte påståendet inte
skicka vidare. Den måste syna eller höja, och den vet själv om påståendet var
sant. Väljer den att höja har den samma val som annars, att titta eller inte och
hur högt hen hoppar.

### Simulera med eller utan LLM

Varje serie ställs in med två val: om LLM:en ska välja dragen, och om den ska
bedöma motståndarna. De två går att välja var för sig.

Utan LLM spelar reglerna hela serien. Med LLM:en på för bedömningen och av för
dragen spelar reglerna och LLM:en bedömer motståndarna. Något särskilt läge för
det behövs inte: det är samma simulator, bara utan LLM i ena eller båda rollerna.

Bedömningen sker en gång per match: varje spelare som bedömer går igenom alla
motståndare. Det kostar ett anrop per bedömare och motståndare, oavsett hur
många omgångar matchen har. När LLM:en också väljer dragen kostar varje drag ett
anrop, alltså ett hundratal per match, och då tar kvoten slut fortare.

Varje match i loggen bär ett läge – policy, llm eller mixed – som säger vem som
beslutade, så det går att se i materialet vem som gjorde vad.

### En spelare utan LLM

En av rollerna, Axel, har ingen LLM. Hans drag räknas fram ur samma
fasta regler varje gång, så hans spel går att lära sig. Resten av det här
avsnittet beskriver de reglerna. 

Axel är simulatorns referens: han visar vad en enkel och oföränderlig taktik
klarar av. Han fungerar också som måttstock när andra taktiker jämförs.

Reglerna är vår konstruktion, inte en upptäckt om Meier. Vi satte ihop dem ur
två tankar: räkna spelvärde, och tro samma sak om bordet varje gång. Att de sedan
spelar hyfsat säger något om spelet. Att de inte bluffar beror bara på att vi
byggde dem så.

Han räknar spelvärde, inte vunna omgångar: att vinna en omgång är inget värt i sig.
Och han har en statistisk syn på bordet – hur ofta en syn brukar lyckas på en
viss nivå. Han lär sig inget om övriga spelare eller deras speltyper, varken
under matchen eller mellan matcherna i en serie.

Tabellerna nedan gäller när hans oförutsägbarhet är noll. I simulatorn är den
0,2, så i en riktig match tar han ibland ett annat, nästan lika bra drag. Det är
avsiktligt: en motståndare ska inte kunna genomskåda honom helt.

#### Omgång för omgång: så sitter han vid bordet

**När det är hans tur att öppna omgången** slår han tärningarna, tittar i bägaren
och säger vad tärningarna visar. Visar de 43 säger han 43. Han bluffar aldrig
frivilligt.

| Tärningarna visar | Han säger |
|---|---|
| vilket värde som helst | samma värde |

**När föregående spelare skickat bägaren** har han inte sett tärningarna. Då
väger han tre svar mot varandra och tar det som har högst spelvärde:

| Påståendet han får | Han gör |
|---|---|
| 21, 11, 22, 33, 44, 55, 66, 65, 64, 63 | **syna** |
| 62, 61, 54, 53, 52, 51, 43, 42, 41, 32 | **skicka vidare** |
| 31 | **slå** |

Han synar helst de **höga** påståendena, för nästan varje slag ligger under
dem.

Säger någon 11 vinner synen i 96 fall av 100. Säger någon 22 vinner synen i 94.
Vid 64 vinner synen fortfarande i 65 fall av 100. Vid 63 vinner den i 58.
Chansen stiger alltså ju högre påståendet är, för då är det allt mindre
sannolikt att tärningarna når upp till det.

Men sannolikheten att vinna är inte hela kalkylen. Han räknar spelvärde, och en syn
som slår fel kan kosta mer än ett liv: är påståendet Meier, eller visar
tärningarna Meier, kostar den två.
Han synar bara när synen har högre spelvärde än att bära påståendet vidare, och
han tror att påståendet håller så ofta tärningarna når upp till det. Undantaget
är omgångens första påstående. Där går tron inte att räkna fram ur tärningarna,
för nivån är ett fritt val, och Axel räknar med att en öppning är sann. Därför
skickar han vidare i stället för att betala för en syn.

Därför går gränsen mellan 63 och 62. Vid 63 ligger tärningarna under påståendet
i 58 fall av 100, och då är synen värd mer än att skicka vidare. Vid 62 håller
påståendet ungefär hälften av gångerna, och då är den inte det. På 11 vinner
synen nästan alltid, och där väger vinsten upp att en fälld syn kan kosta två
liv.

**När han slår** skakar han bägaren på nytt. Oftast lyfter han på locket och
tittar. Ibland avstår han, och då säger han ett högre påstående utan att veta
vad tärningarna visar. Räcker det han ser över det förra påståendet säger han
det. Räcker det inte säger han nästa steg i ordningen.

När bägaren gått ett helt varv tillbaka till honom får han inte skicka vidare.
Han väljer mellan att syna och att höja, och valet avgörs av vad han vet om sitt
eget påstående: vet han att det är falskt synar han, för då betalar någon annan.
Vet han att det är sant, eller vet han inget, höjer han hellre. Höjer han slås
tärningarna om, och då finns ett nytt val: titta på de nya tärningarna, eller
påstå utan att titta. Valet är slumpmässigt, och chansen att han avstår från
titten är hans oförutsägbarhet delad med två. Med Axels 0,2 blir det ett fall av
tio. Samma chans gäller varje gång han höjer, alltså också när han slår på någon
annans påstående. Avstår han måste han säga ett högre påstående utan att veta
vad tärningarna visar.

#### Ett exempelparti

Partiet nedan är iscensatt. Alla tre spelar med räkneregeln, utan LLM och utan
oförutsägbarhet. Det är alltså ingen vanlig match: i en riktig match kan Berit
och Cecilia fatta sina beslut med en LLM. Men varje drag är det maskinen skulle
göra med den profilen. Berit har samma profil som Axel, Cecilia har högre
försiktighet, och det syns i det sista svaret.

Tre spelare: Axel, Berit och Cecilia. Alla har tre liv. Turen går Axel → Berit
→ Cecilia.

**Axel öppnar omgången.** Han tittar i bägaren och ser 51. Han säger **51**, för
det är vad tärningarna visar. Ingen bluff.

**Berit får 51.** Det är omgångens första påstående, och då **skickar hon
vidare**. Hon synar inte, och hon slår inte: Axel öppnade med vad tärningarna
visade, och en öppning räknar hon som sann. Att betala för en syn på det vore att
betala för ingenting.

**Cecilia får 51.** Hon skickar vidare hon också, av samma skäl. Nu har
påståendet gått ett helt varv och är tillbaka hos Axel.

Han vet att 51 är sant, för han såg det själv. Att syna vore att betala ett liv
för ingenting, så han **höjer**. Han slår om bägaren och tittar. Tärningarna
visar mindre än 51, alltså mindre än det han måste höja över. Men regeln säger
att den som slår måste säga högre, så han säger **52**. Här är han tvingad att
bluffa.

Påståendet 52 restes över ett annat, och där svarar tärningarna: de når 52 i sju
fall av tio, så Berit skickar vidare. Cecilia gör detsamma, och bägaren går ett
varv igen. Nu vet Axel att 52 är falskt, för han såg 32 när han sa det. Han
**synar**, och det är Cecilia som skickade vidare sist som bär påståendet.
**Cecilia förlorar ett liv**, och Axel har vunnit ett utan att riskera något.

Så slutar omgången, och nästa börjar hos Berit. Lägg märke till vad som hände:
Axel bluffade aldrig frivilligt – han sa 51 när han hade 51. Bluffen kom av
regeln, som tvingade honom att höja över sitt eget slag. Men när bluffen gått ett
helt varv blev den värd ett liv, och det är den nya regeln från 2026-12-21. Förut
gick varvet bara runt och Axel fick höja igen.

#### Sex grundregler

Det här är Axels regel i korthet. Den som vill spela som han kan följa den
utan att läsa tabellerna ovan. Reglerna gäller exakt när oförutsägbarheten är
noll; med 0,2 tar han ibland ett annat, nästan lika bra drag.

1. **Öppnar du omgången: säg vad tärningarna visar.** Alltid. Ingen bluff.
2. **Får du ett påstående på 21, 11, 22, 33, 44, 55, 66, 65, 64 eller 63,
   syna.** Där ligger tärningarna under påståendet oftare än inte, och då är
   synen värd priset. Undantaget är omgångens första påstående: där skickar du
   vidare, för du ljuger inte själv när du inte måste.
3. **Får du 62, 61, 54, 53, 52, 51, 43, 42, 41 eller 32, skicka vidare.** Där
   håller påståendet oftast, och en syn är bara en kostnad.
4. **Får du 31, slå.** En syn kan aldrig gå hem på 31, för tärningarna når
   alltid dit.
5. **Bluffade du? Då var du tvingad.** Den som måste höja över ett påstående som
   tärningarna inte täcker har inget val. Höj då bara ett steg, aldrig mer.
6. **Får du bägaren tillbaka och vet att du bluffade: syna.** Då betalar den som
   skickade vidare sist, och du riskerar inget. Vet du att påståendet är sant,
   eller vet du inget, höj i stället.

#### Varför han inte bluffar

Därför att vi byggde honom så. Regeln säger: säg vad tärningarna visar. Bluffen
är alltså bortvald i konstruktionen av Axels speltaktik, inte upptäckt som olönsam.

Skälet att välja bort den är att en bluff som ingen synar inte gav honom
något: varvet gick bara runt. Efter 2026-12-21 ger den ett liv, för då får han
bägaren tillbaka och kan syna sin egen lögn. Han bluffar ändå inte frivilligt,
för taktiken säger att han säger vad tärningarna visar. Men den bluff som regeln
tvingar fram är inte längre gratis, och det är den största skillnaden mot hur
simulatorn spelade före 2026-12-21.

En människa kan bluffa för att bli svår att genomskåda. Den mekanismen finns inte hos
Axel: han lär sig inget om dig under matchen, så det finns ingen att lura.

#### Det han aldrig gör

Han lär sig inget om dig under matchen, och inget mellan matcherna heller –
samma regler gäller i omgång 1 som i
sista omgången. Han satsar inte på att vinna omgången, utan på att överleva
matchen. Och han bluffar aldrig för nöjes skull, bara när regeln tvingar honom.


## Vad du kan göra i webbappen

- Om simulatorn – vad simulatorn är, del för del, för den som är ny.
- Profilen – de fyra parametrarna, och talen de sju spelarna har i dag.
- Speltaktiken – hur en spelare väljer bland de tre svaren, med talen för den
  spelare du väljer, och varför.
- Spelarna – de sju spelarna, deras profiler, och en kryssruta för vilka som ska
  vara med.
- Enskild spelare – skriv in två tärningar och se vad en spelare svarar, eller
  låt spelaren möta ett påstående och se vad hen gör då.
- En match – spelarna spelar mot varandra, ett steg i taget eller
  hela matchen. Loggen visar varje påstående, varje syn och vem som förlorade
  liv, och under varje svar står varför spelaren valde det: vad synen, att skicka
  vidare och att slå hade för spelvärde. När matchen är slut kommer en
  slutbedömning där de spelare som bedömer de andra säger vad de kom fram till.
- Matchserie – kör många matcher och få statistik. Per serie väljer du om
  LLM:en ska välja dragen och om den ska sköta bedömningen av
  motståndarna. Bordet minns alltid mellan matcherna, så serien spelas i ordning.
  Sammanfattningen visar bortfall och vilka modeller som faktiskt svarade.
- Matchanalys – välj bland matchloggarna och ställ frågor om materialet. Svaren
  kommer från en LLM och kan innehålla diagram.
- Spelarsimulering – många serier i följd, med ny dragning av slumpspelarna i
  varje. Körningen checkas in samlad när alla simuleringar är klara, så att
  profiler och taktiker går att jämföra över tid.
- Simuleringsanalys – välj bland simuleringskörningarna och ställ frågor om de
  dragna profilerna, taktikerna och nyckeltalen. Samma frågespråk som
  Matchanalys, men andra tabeller.

---

## Vad resultaten betyder

Maskinen mäter ingenting åt dig, men den ger underlag. Efter en matchserie kan
du titta på två frågor:

- Vilken spelstil som vinner oftast. Här finns bara ett mått: den som står kvar
  sist har vunnit, för den som mist tre liv är ute. Det finns ingen poängliga.
- Om motståndarprofileringen lönar sig. Cecilia, David, Elsa, Filip, Görel, Helge, Inga och Johan bedömer
  motståndarna, Axel och Berit inte alls. Varje variant lyfter också en egen
  dimension, så skillnaden mot Berit är inte ren bedömning. Syns
  motståndarprofileringen ändå, eller väger tur och bordets övriga spelare
  tyngre?

Om det sista: `opponent_profiling` är medvetet satt lågt, och taket för hur mycket
motståndarprofileringen får väga är strängt. Det betyder inte att det är
värdelöst att bedöma motståndarna – det betyder att LLM:en inte vill överskatta
en gissning byggd på få synar. Om motståndarprofileringen inte syns i siffrorna
är det en upplysning om bedömningsmodellen, inte om spelet.

En viktig varning: enstaka matcher säger nästan ingenting. Meier har hög
slump i sig, och flera spelare med liv som tar slut gör att en enskild match kan
vända på en enda syn. Kör hellre flera hundra matcher än tio.

### Bortfall räknas och redovisas

En match kan falla bort. Ett LLM-anrop kan ge upp efter sina omförsök, eller
svara med något som inte går att tolka. Då blir det ingen match.

Det gäller både dragen och bedömningen. Räkneregeln tar aldrig över åt en LLM
som inte svarade:
en serie där LLM:en valde dragen och en där den bara bedömde motståndarna har
samma krav, att svaren kom från LLM:en. En bedömning som fallerar blir alltså
ett bortfall, inte en tyst övergång till bordets aritmetik.

Ett bortfall stannar inte serien. Nästa match spelas som vanligt. Bortfallet
redovisas i stället separat, med orsak, så att du ser hur stor andel som föll
bort och varför.

Det spelar roll för tolkningen. Om LLM:en är överbelastad och en tiondel av
matcherna faller bort, då är det de *spelade* matcherna du jämför — inte de
tänkta. Utan bortfallsraden skulle serien se hel ut.

Kontrollera därför alltid bortfallsandelen innan du litar på en liten skillnad
mellan två roller. Faller mycket bort är underlaget tunnare än det ser ut.

### Vilka modeller som svarade

Serien kan tyst byta modell. Om den valda modellen är överbelastad prövas en
reservmodell, och då svarar en annan modell än den du valde.

Därför räknas varje lyckat svar per modell — både när LLM:en väljer dragen och
när den bedömer motståndarna — och sammanfattningen visar raden
*"Modeller som svarade"*. Står det bara en modell där fick hela serien svar
från den du valde. Står det två är serien blandad, och då gäller slutsatserna
blandningen — inte den modell du trodde du körde.

Det är samma sak som med bortfall: en blandad serie ska synas, inte döljas.

---

## Vad du kan prova

Öppna fliken *Enskild spelare*, välj en roll och mata in två tärningar. Du får
se vad just den spelaren svarar på slaget.

Byt sedan roll och slå samma tärningar igen. Samma slag, samma regler, olika
profil – det är själva poängen med maskinen.

Prova också att köra en hel match och läsa loggen: varje påstående, varje syn och
vem som förlorade liv står med.
