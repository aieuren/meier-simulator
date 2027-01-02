# Vad en spelare tror om ett påstående

Ett påstående ligger på bordet. Spelaren ska avgöra hur ofta det är falskt, och
det talet styr alla tre svaren. Det här dokumentet beskriver hur bilden **borde**
byggas. Det sätter inga tal: talen följer av reglerna och av tärningarna, och av
vad spelaren har sett vid bordet.

Skrivet innan koden ändras, så att modellen går att pröva mot en text i stället
för mot en känsla.

## Tre saker ett påstående kan vara

- **Sant** — tärningarna når upp till det.
- **Bluff** — tärningarna når inte upp. Antingen för att spelaren *måste* höja,
  eller för att spelaren *valde* det.
- **Underspel** — tärningarna når högre än påståendet. Spelaren säger mindre än
  hen vet.

Underspelet är bluffens spegelbild och är lätt att glömma. Den som säger 44 med
22 i bägaren ljuger inte, men påståendet är svagare än handen. För den som ska
syna är det sämsta möjliga: påståendet håller, och synen kostar ett liv.

## Fyra situationer

Tabellen gäller den som **säger** påståendet. Den som ska syna ser bara en del
av det.

| Hur påståendet uppstod | Vad bordet ser | Vad det betyder |
|---|---|---|
| Spelaren öppnar omgången | att spelaren slog och tittade | Fritt val: det sanna, ett högre eller ett lägre värde. En bluff här är frivillig och kräver ett skäl, eftersom ett högre påstående syns oftare. Bastaktiken säger sanningen och räknar inte med annat (`antagen_bluffrisk_i_öppningen: 0`). |
| Spelaren slog om och tittade | att spelaren slog och tittade | Sanningen är gratis igen. En bluff är frivillig, och påståendet måste över det som redan står. |
| Spelaren slog om utan att titta | att spelaren slog utan att titta | Spelaren vet inte vad tärningarna visar. Påståendet är en gissning, och en hög gissning är oftast falsk. |
| Ett fullt varv: spelaren väljer att höja | att bägaren gått laget runt, och om spelaren tittade | Som ovan, men påståendet måste över spelarens eget. Räcker inte tärningarna är det en bluff, vare sig spelaren vill eller inte. Väljer spelaren i stället att syna blir påståendet aldrig en bluff i den här sorten. |

Allt som hänt i omgången är känt för alla vid bordet: vem som öppnade, varje
påstående, och om spelaren tittade efter sitt slag. Det som inte är känt är vad
tärningarna visar — och alltså vad spelaren faktiskt hade.

**Klivets storlek.** Med *kliv* menas hur många steg över det som stod ett
påstående ligger. Det är det bordet ser. (Hur långt över spelarens egna tärningar
påståendet ligger är något annat, och det syns inte.)

En regel som **alltid** höjer ett steg är läsbar. Bordet lär sig snabbt att ett
enstegskliv betyder svaga tärningar — precis som en regel som alltid höjer till
66 blir läsbar. En rimlig spelare varierar därför klivet: ett steg, några steg,
ibland ganska mycket, så länge påståendet inte blir så högt att det börjar löna
sig att syna.

Följden är obekväm men viktig: **klivets storlek går inte att läsa** när spelaren
har valt att dölja den. Taktiken `sätt_att_bluffa: trolig` gör precis det, och
`minsta` gör motsatsen och är läsbar.

Hur mycket den som svarar misstänker ett litet kliv är i sin tur ett tal,
`misstro_mot_små_höjningar`: 0 betyder att spelaren bara går på tärningarnas odds,
och 1 att en höjning på ett kliv nästan alltid antas vara en bluff.

Bastaktikens egen regel är läsbar på ett annat sätt: efter en titt säger den
alltid vad tärningarna visar när det är lagligt, och minsta möjliga höjning när
det inte är det. Det är en egenskap hos regeln, inte ett antagande om bordet.
Samma flagga styr slaget utan titt, så "alltid" gäller båda fallen.

Ett påstående som bara gått vidare, utan att någon höjt, är fortfarande samma
påstående. Ansvaret flyttas, inte påståendet.

## Vad bilden blir

**Tärningarna får svara** — utom vid öppningen. Efter omgångens första påstående
frågar spelaren hur ofta tärningarna når upp till det som sades, och det talet
gäller:

- 32 håller i 95 fall av 100.
- 65 håller i 27 fall av 100.
- Meier håller i 3 fall av 100.

Det är den grövsta bilden som finns, och den enda som inte är en gissning om hur
motståndaren väljer nivå. Priset är att den inte skiljer en ärlig spelare från en
bluffare: den ser bara hur svårt påståendet är att ha.

**Öppningen är undantaget.** Reglerna säger att den som öppnar får påstå det
sanna, ett högre eller ett lägre värde. Nivån är alltså ett fritt val, och
tärningarna säger ingenting om vad valet blev: en bluffad öppning är falsk
oavsett nivå, en ärlig är sann oavsett nivå. Hur ofta en öppning är en bluff går
inte att räkna fram ur tärningarna. Det är ett tal, ``antagen_bluffrisk_i_öppningen``, och
bastaktiken sätter det till noll — den säger sanningen när den öppnar och räknar
inte med annat av andra.

Ett högre påstående har ett pris, och priset har två delar. Synen vinner oftare
ju högre påståendet är: 4,6 fall av 100 vid 32 och 73 vid 65. Och synrisken
stiger med nivån, eftersom ett högre påstående är billigare att syna. En bluff
vid öppningen måste därför tjäna igen båda på något annat sätt — till exempel
genom att pressa nästa spelare att slå och själv bli tvungen att bluffa. Det är
en avvägning, inte en omöjlighet.

Det gäller även när bordet har statistik. Talen i modellen räknas per nivå, inte
per situation, så de säger ingenting om just öppningar — och då flyttar de inte
heller bilden där.

De tre andra situationerna styr fortfarande inte bilden. De finns för att
bedömningen senare ska kunna skilja dem åt: en spelare som alltid höjer ett steg,
eller alltid höjer till 66, är läsbar — och då ska bilden flytta sig från
tärningarna mot det spelaren faktiskt gör.

## Det som inte går att räkna fram

Tre saker hör till spelaren och inte till reglerna:

- **Hur ofta motståndaren höjer mer än nödvändigt.** Den frivilliga bluffen syns
  bara i beteendet.
- **Hur ofta motståndaren säger mindre än hen vet.** Underspelet.
- **Hur ofta motståndaren väljer ett högre påstående än hen måste.** Ett stort
  kliv kan inte härledas ur reglerna. Det är ett val, och ett val som säger att
  spelaren inte spelar som vi räknade med.

Båda är sådant spelaren lär sig vid bordet. De är **korrigeringar ovanpå
strukturen**, inte en procentsats som gäller alla påståenden.

## Frivilliga skäl som bastaktikens regel inte använder

Bastaktikens regel bluffar bara när den tvingas till det, och säger aldrig lägre
än vad tärningarna visar. Det är en egenskap hos **regeln**, inte ett faktum om
spelare: profiler med oförutsägbarhet hoppar ibland högre när de slår, och en
LLM-spelare kan göra vad som helst. Skälen är värda att komma ihåg när
speltaktiker senare jämförs:

**Trappa upp.** Spelaren har 22 men får 41 till sig och säger 44 i stället för
22. Påståendet är sant men svagt. Går bägaren ett varv utan syn måste spelaren
höja, och kan då gå till 33 — fortfarande under handen. Ett varv till: 22. Varje
varv är ett nytt tillfälle att bli synad på ett sant påstående, och den som i
stället slår om tvingar sig själv in i en bluff. En stark hand har gjorts om
till flera prövningar för bordet.

**Säga mindre än man vet vid öppningen.** Samma sak i liten skala: att öppna på
41 med 22 i bägaren skapar osäkerhet och lämnar utrymme att höja senare utan att
ljuga.

Båda gör påståendet **mer** trovärdigt än nivån antyder, och båda är osynliga för
den som bara ser nivån. Därför kan bilden inte vara renodlat strukturell.

## Varför det här dokumentet finns

Basmodellen räknade med en fast andel bluffar — fyra av tio — för varje
påstående, och lade sedan tärningarna som ett tak över misstanken.

Det var fel åt båda hållen. På ett högt påstående säger strukturen ungefär nio av
tio, och modellen sa fyra av tio: för godtrogen precis där synen avgörs. På ett
lågt påstående håller det nästan alltid, och där var taket rätt — men ett tak
kan aldrig höja en misstanke, så det kunde inte rädda de höga påståendena.

Följden blev en spelare som aldrig synade, och matcher där inga liv förlorades.

## Beslutet

Bastaktiken bygger på tärningarna. Kliv, titt och historik finns tillgängligt och
är känt för alla vid bordet, men grunden räknar inte med det: en modell som väger
in allt blir svår att förklara, och en modell som antar att motståndaren delar vår
egen vana kan aldrig upptäcka en duktig spelare. Det som ska flytta bilden är
bedömningen, när bordet visat ett mönster.
