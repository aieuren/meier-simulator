# Att göra

Beslutade ändringar som inte är gjorda än. Inget i den här filen är infört.

Bakåtkompatibilitet behövs inte. Loggarna kan slängas och matcherna köras om, så
ett ändrat loggformat är fritt fram.

Ordlistan är satt så långt: skickat vidare och fullt varv, och runda betyder
spel fram till en syn.

## 1. Ensa termerna — bordet är utgångsordet

Samma sak heter olika saker i kod och dokumentation: "global", "population",
"bordet". Utgångsordet ska vara bordet.

Basnivåerna behöver dessutom skilja på tre saker som i dag låter likadana:

- utgångsvärdet: det valda värdet innan någon avslöjats
- bordets nivå: vad bordet visat hittills, räknat live
- bordets summa: antal gånger något hänt, räknat live

I dag är det bara summan som räknas live. Bluffnivån, synfrekvensen och
svarsvariationen är konstanter i koden, och de ändras aldrig under en match.
Punkt 4 ändrar på det; namnen ska säga skillnaden redan nu.

## 2. Minne per serie

I dag är motståndarbilden per match och slängs när matchen tar slut. Den ska i
stället höra till serien: spelarna sitter kvar vid bordet och lär känna varandra
över flera matcher.

Det som krävs:

- serien äger minnet, inte matchen
- minnet sitter per motståndare
- taket blir kumulativt, alltså hur många gånger har jag sett just dig avslöjad

Följden är att matcherna i en serie inte längre är oberoende. Jämförelser ska
göras mellan serier, inte mellan enskilda matcher.

## 3. Två LLM-brytare per serie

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

## Inte nu

Punkter som vi medvetet skjuter upp.

Ordningen i historiken. Läsaren ser summor, inte i vilken ordning sakerna
hände, så en motståndare som bluffade tidigt och skärpte sig sent ser likadan ut
som en som gjorde tvärtom. Att väga in ändrat beteende över tid är för svårt
just nu.
