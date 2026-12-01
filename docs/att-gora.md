# Att göra

Beslutade ändringar som inte är gjorda än. Inget i den här filen är infört.

Bakåtkompatibilitet behövs inte. Loggarna kan slängas och matcherna köras om, så
ett ändrat loggformat är fritt fram.

Ordlistan är satt: skickat vidare och fullt varv, runda betyder spel fram till en
syn, bluff i stället för lögn, och bordet i stället för population eller global.
Utgångsvärdet är det valda talet, bordets nivå är vad bordet visat, och bordets
summa är antalet gånger något hänt.

## 1. Minne per serie

I dag är motståndarbilden per match och slängs när matchen tar slut. Den ska i
stället höra till serien: spelarna sitter kvar vid bordet och lär känna varandra
över flera matcher.

Det som krävs:

- serien äger minnet, inte matchen
- minnet sitter per motståndare
- taket blir kumulativt, alltså hur många gånger har jag sett just dig avslöjad

Följden är att matcherna i en serie inte längre är oberoende. Jämförelser ska
göras mellan serier, inte mellan enskilda matcher.

## 2. Två LLM-brytare per serie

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

## 3. När bedömningen görs

Dokumentationen säger att spelaren bedömer motståndarna **efter** matchen, en gång
per match och spelare, och spelar matchen på den bild hen redan har. Koden gör
inte det: `OpponentReader.profile()` räknar om bilden så fort nytt offentligt
bevis tillkommit, och bilden hämtas vid varje beslut. Mätt i en match mellan
axel, cecilia, david och elsa ändrades Cecilias bild av David tre gånger under
partiet.

Frågan som ska avgöras:

- **Låst bild, som texten säger.** Bilden fryses när matchen börjar och revideras
  först när matchen är slut. Det ger en läsning per spelare och motståndare och
  match i stället för en per nytt bevis, och spelaren spelar då på det hen visste
  sedan förra matchen.
- **Levande bild, som koden gör i dag.** Bilden uppdateras löpande när nya synar
  avslöjas. Fler anrop, men spelaren reagerar på bordet här och nu och rutan
  "Motståndarbilder" visar en bild som växer fram.

Loggen sparar en bild per match, och det är den sista som gäller. Med en låst bild
blir den sparade bilden exakt den bedömning som görs vid matchens slut.

Valet påverkar både resultaten och kvotförbrukningen, så det ska avgöras innan
serierna körs på nytt.

## Inte nu

Punkter som vi medvetet skjuter upp.

Ordningen i historiken. Läsaren ser summor, inte i vilken ordning sakerna
hände, så en motståndare som bluffade tidigt och skärpte sig sent ser likadan ut
som en som gjorde tvärtom. Att väga in ändrat beteende över tid är för svårt
just nu.
