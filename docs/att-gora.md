# Att göra

Beslutade ändringar som inte är gjorda än. Inget i den här filen är infört.

Bakåtkompatibilitet behövs inte. Loggarna kan slängas och matcherna köras om, så
ett ändrat loggformat är fritt fram.

## 1. Alla påståenden ska räknas, med typ

I dag räknas bara påståenden där spelaren tittat på sina tärningar. Två slag
försvinner helt ur motståndarprofilen:

- eget slag, utan att titta, och sedan påstående
- buren vidare utan att titta: spelaren skickar vidare samma påstående

Speltekniskt är de likvärdiga med ett påstående efter titt. Den som skickar
vidare bär till och med risken, för hållaren förlorar livet när ett påstående
fälls av en syn. Ändå lämnar den handlingen inget spår i profilen.

Ändringen: räkna varje påstående, med en typ — efter titt, utan titt, buret
vidare, full runda. Vikten ska inte bakas in i räkningen. Sekreteraren räknar
per typ, läsaren dömer.

## 2. Byt namn på "tvingad höjning"

Sitsen är inte mer tvingande än någon annan höjningssits. Spelaren väljer
fortfarande om hen ska titta och hur högt hen hoppar. Det enda som skiljer är
att skicka vidare inte finns som alternativ.

Namnet bör beskriva situationen i stället för känslan av tvång, till exempel
full runda utan syn. Koden, loggen och dokumentationen använder samma ord.

## 3. Ensa termerna — bordet är utgångsordet

Samma sak heter olika saker i kod och dokumentation: "global", "population",
"bordet". Utgångsordet ska vara bordet.

Termerna behöver också skilja på två saker som i dag låter likadana:

- bordets summa: antal gånger något hänt i den här matchen, räknat live
- bordets snitt: ett fryst standardvärde, mätt på många tidigare matcher

Snittet mäts alltså inte vid det här bordet. Bluffnivån, synfrekvensen och
svarsvariationen är konstanter i koden, och de ändras aldrig under en match.
Bara summan räknas live.

Namnen ska säga det, så att ingen tror att snittet är bordets eget. Ett bord där
alla synar ovanligt ofta bedöms ändå mot standardvärdet, och då ser alla ut som
helt vanliga.

## 4. Minne per serie

I dag är motståndarbilden per match och slängs när matchen tar slut. Den ska i
stället höra till serien: spelarna sitter kvar vid bordet och lär känna varandra
över flera matcher.

Det som krävs:

- serien äger minnet, inte matchen
- minnet sitter per motståndare
- taket blir kumulativt, alltså hur många gånger har jag sett just dig avslöjad

Följden är att matcherna i en serie inte längre är oberoende. Jämförelser ska
göras mellan serier, inte mellan enskilda matcher.

## 5. Två LLM-brytare per serie

Bedömningen av andra och spelarens egna drag ska kunna slås på och av var för
sig, och valet gäller en hel serie.

| drag | bedömning | vad det är |
|---|---|---|
| mekaniska | mekanisk | helt utan språkmodell, som utvärderingsläget i dag |
| mekaniska | LLM | regler som spelar, språkmodell som läser motståndarna |
| LLM | mekanisk | modellen väljer dragen, bilden räknas |
| LLM | LLM | som i dag |

Det finns alltså inget särskilt utvärderingsläge. Det är en serie med båda
brytarna av. Med bedömning en gång per match och spelare blir det fyra anrop per
match. Valet ska stå i loggen per serie, så att resultaten går att skilja åt
efteråt.

## 6. Utgångsvärden: form från tärningarna, nivå ansatt

Innan någon avslöjats behöver spelaren en tro på hur ofta ett påstående är
sant. I dag kommer den ur en tabell som mättes på tidigare matcher, och ur
bluffnivån 0,715. Båda är mätningar av hur våra egna agenter råkade spela.

Ersättningen:

- formen kommer från tärningarna: ett lågt påstående är ofta sant, ett högt
  sällan. Det är ett faktum om reglerna.
- nivån, alltså hur mycket folk ljuger utöver det, är ett beteende och kan inte
  härledas. Den ansätts som ett defaultvärde.

Det behövs inget defaultvärde för bilden av motståndarna. I den grova designen
finns ingen bild förrän underlaget finns, och okänd är inget tal.

Utgångsvärdet ska hålla emot en del, så att bordets egen nivå tar över gradvis.
Blir startvärdena konstiga syns det i seriens första match, och då tittar vi på
dem igen.

Samma behandling gäller alla tre basnivåerna: bluffnivå, synfrekvens och
svarsvariation. Den sista har ingen form att hämta ur reglerna, så för den
behövs inget utgångsvärde alls om bilden inte finns förrän underlaget finns.

Defaulten prövas beteendemässigt: spela några serier med båda LLM-brytarna av
och se om spelet ser ut som Meier, alltså synfrekvens, bluffrekvens, rundlängd
och matchlängd. Att välja ett tal så att spelet blir rimligt är inte samma sak
som att baka in en mätning.

Risken är begränsad: defaulten spelar bara roll i seriens första match, och
minnet vid matchstart gör det synligt i loggen.

En detalj som styrker bytet: i den uppmätta tabellen står påstående 31 som
0,000 sant, alltså aldrig sant. Det ser ut som en mätlucka som blev en siffra.

## Inte nu

Punkter som vi medvetet skjuter upp.

F. Ordningen i historiken. Läsaren ser summor, inte i vilken ordning sakerna
hände, så en motståndare som bluffade tidigt och skärpte sig sent ser likadan ut
som en som gjorde tvärtom. Att väga in ändrat beteende över tid är för svårt
just nu.
