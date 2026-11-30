# Att göra

Beslutade ändringar som inte är gjorda än. Inget i den här filen är infört.

Bakåtkompatibilitet behövs inte. Loggarna kan slängas och matcherna köras om, så
ett ändrat loggformat är fritt fram.

Ordlistan är satt så långt: skickat vidare och fullt varv, och runda betyder
spel fram till en syn.

## 1. Påståendetyperna: facit per sort

Räkningen är införd. Sekreteraren räknar fyra sorter: efter titt, utan titt,
skickat vidare och fullt varv.

Kvar är facit. I dag delar avslöjade påståenden bara upp sig i efter titt och
utan titt, och ett påstående som skickats vidare räknas inte alls när det fälls.

Ändringen: facit räknas per sort, och vikten flyttas från sekreteraren till
läsaren. Sekreteraren räknar, läsaren dömer.

## 2. Ensa termerna — bordet är utgångsordet

Samma sak heter olika saker i kod och dokumentation: "global", "population",
"bordet". Utgångsordet ska vara bordet.

Basnivåerna behöver dessutom skilja på tre saker som i dag låter likadana:

- utgångsvärdet: det valda värdet innan någon avslöjats
- bordets nivå: vad bordet visat hittills, räknat live
- bordets summa: antal gånger något hänt, räknat live

I dag är det bara summan som räknas live. Bluffnivån, synfrekvensen och
svarsvariationen är konstanter i koden, och de ändras aldrig under en match.
Punkt 5 ändrar på det; namnen ska säga skillnaden redan nu.

## 3. Minne per serie

I dag är motståndarbilden per match och slängs när matchen tar slut. Den ska i
stället höra till serien: spelarna sitter kvar vid bordet och lär känna varandra
över flera matcher.

Det som krävs:

- serien äger minnet, inte matchen
- minnet sitter per motståndare
- taket blir kumulativt, alltså hur många gånger har jag sett just dig avslöjad

Följden är att matcherna i en serie inte längre är oberoende. Jämförelser ska
göras mellan serier, inte mellan enskilda matcher.

## 4. Två LLM-brytare per serie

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

## 5. Utgångsvärden: form från tärningarna, nivå ansatt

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

Utgångsvärdet ska hålla emot en del, så att bordets nivå tar över gradvis.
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

Ordningen i historiken. Läsaren ser summor, inte i vilken ordning sakerna
hände, så en motståndare som bluffade tidigt och skärpte sig sent ser likadan ut
som en som gjorde tvärtom. Att väga in ändrat beteende över tid är för svårt
just nu.
