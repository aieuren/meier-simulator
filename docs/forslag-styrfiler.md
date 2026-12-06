# Styrfiler för Meier-simulatorn — förslag version 2

**Status:** förslag för second opinion. Inget är infört, ingen kod är ändrad.
Ersätter version 1 (tabellförslaget); ändringarna listas sist i filen.

## Utgångspunkt

Styrfilerna är källan. Att ändra i en fil ska ändra spelet, utan kodändring.
Tre sorters filer:

| Fil | Svarar på | Exempel |
|---|---|---|
| Profil | Vilka värden spelaren har | `profiler/axel.yaml` |
| Speltaktik | Hur spelaren väljer drag | `taktiker/ev.yaml` |
| Prompt | Hur spelaren talar och tänker (bara LLM) | `prompts/roll/cecilia.md` |

Profil och speltaktik byts bara mellan serier, aldrig under en match eller en
pågående serie. Taktikens namn säger vad den gör (`ev`, `syna-högt`), inte vem
som använder den.

## 1. Taktikfilen beskriver regeln, inte resultatet

Dagens taktik är en uträkning, inte en tabell. Filen skriver därför ut räkningen
med namngivna deluttryck:

```yaml
taktik: ev
regler: meier-2026-12
spelrum: fritt                 # strikt | nära | fritt, se punkt 5
beskrivning: >
  Väger syna, skicka och slå mot varandra i förväntade liv.

parametrar: [försiktighet, statistik, oförutsägbarhet]

beräkna:
  tröghet:  0.13 + 0.10 * (0.5 - försiktighet)
  tro:      statistik * nivå + (1 - statistik) * 0.4
  synchans: 0.10 + 0.40 * styrka
  brus:     0.15 * oförutsägbarhet
  syna:     tro * vinst - (1 - tro) * förlust + tröghet
  skicka:   synchans * ((1 - vinstchans) * förlust - vinstchans * vinst)
  slå:      skicka vid minsta höjning

öppna omgången:
  påstå: det tärningarna visar, annars minsta höjning

svara på påstående:
  välj störst: [syna, skicka, slå]

slå:
  titta: alltid
  påstå: det tärningarna visar, annars minsta höjning
  ibland: { sannolikhet: oförutsägbarhet, gör: slumpvis högre höjning }

fullt varv:
  titta: alltid
  ibland: { sannolikhet: 0.5 * oförutsägbarhet, gör: påstå utan att titta }
```

Talen som i dag ligger i koden flyttar in i filen: `START_BLUFF_LEVEL`,
`CALL_INERTIA_BASE`, `CALL_INERTIA_CAUTION`, `CALL_FLOOR`, `CALL_SLOPE`,
`UNPREDICTABILITY_SPAN`, plus de fyra parametrarna. Ändrar man ett tal får man
ett annat spel — det är hela poängen.

Två rader är lätta att missa och måste med för att filen ska ge dagens Axel:
`ibland` under `slå` (annars slår han oftare på låga påståenden) och faktorn
`0.5` på fullt varv (annars tittar han bort dubbelt så ofta som i dag).

## 2. Tabellen utgår

Version 1 föreslog en tabell med ett drag per påstående plus gränsfall. Den
stryks, av tre skäl: den kan inte uttrycka en regel (bara dess resultat), den
gör `försiktighet` och `statistik` betydelselösa, och en tabellrad kan vara fel
utan att något larmar. `gränsfall` och `huvudval` utgår som begrepp.

## 3. Omfång i stället för checklista

Varje beslutspunkt har de namn den får läsa. Ett okänt namn = filen laddar inte.

| Beslutspunkt | Finns | Finns inte |
|---|---|---|
| Öppna omgången | `tärningarna`, `lagliga` | `påståendet` |
| Svara på påstående | `påståendet`, `vinst`, `förlust`, `vinstchans`, `styrka`, `nivå`, `liv`, `spelare_kvar` | `tärningarna` |
| Slå | `påståendet`, `lagliga`, sedan `tärningarna` om hon tittar | — |
| Fullt varv | `påståendet`, `lagliga` | `tärningarna` |

Kravet "inget villkor får nämna tärningarna när spelaren svarar" blir därmed
maskinellt: namnet finns inte i omfånget.

## 4. Spelfakta i kod, taktik i fil

`vinst`, `förlust`, `vinstchans`, `styrka` och `nivå` räknas fram som i dag ur
`CALL_ODDS` och `legality`. Filen får bara använda dem. Fallbacks — till exempel
att `nivå` faller tillbaka på 0,4 när ingen bedömning finns — bor i koden, inte
i varje fil.

## 5. Spelrum: hur mycket modellen får bestämma själv

En taktik ger en **rekommendation**. Hur mycket frihet motorn ger en LLM-spelare
avgörs av en rad i filen:

| Spelrum | Modellen får välja | Vad det mäter |
|---|---|---|
| `strikt` | bara rekommendationen | Hur väl en LLM följer en skriven taktik |
| `nära` | rekommendationen + drag inom en marginal (`marginal: 0.05` liv) | Hur den väljer där taktiken är osäker |
| `fritt` | **alla lagliga drag**; rekommendationen visas som "din instinkt" | Hur en LLM spelar när den får tänka själv |

`fritt` är standard, för det är dagens beteende. `strikt` är det nya
experimentet, inte en inskränkning av det gamla. För en regelspelare spelar raden
ingen roll: hon följer rekommendationen.

Det här är lösningen på att version 1 låste LLM:en till två förvalda drag. Med
`fritt` är modellen guidad av prompten och bunden bara av reglerna — vilket är
förutsättningen för att kunna spela mindre rigoröst än en uträkning.

## 6. Avvikelsen bokförs

När modellen får avvika måste avvikelsen synas. Varje LLM-beslut loggar
rekommendation, valt drag, om det avvek, och modellens skäl. Då blir "mindre
rigorös" en siffra: **avvikelsefrekvens per profil**, och om avvikelserna vinner
eller förlorar liv.

## 7. Prompten som fil

```markdown
<!-- prompts/roll/cecilia.md -->
Du undviker att förlora liv och synar helst när du är ganska säker.
{spelstil}
```

`{spelstil}` renderas ur parametrarna, så siffrorna i texten kan aldrig säga
emot siffrorna i profilen. Resten av filen är fri att skriva om — det är där en
"mindre rigorös" spelstil kan bo, i ord. Regeltexten delas av alla promptar och
vaktas av ett test mot `legality.py`; de lagliga dragen genereras ur koden och
skrivs aldrig för hand.

## 8. Undantag, för det formeln inte klarar

```yaml
undantag:
  - när: påståendet är Meier
    gör: syna
  - när: liv är 1 och påståendet är 11
    gör: syna
```

Samma uttrycksspråk som formlerna. Ger också livsberoende och "alltid Meier"
utan ny maskin.

## 9. Kontroller vid inläsning

Filen laddar inte om något är fel: giltig YAML, schema, dubblettnycklar
(PyYAML skriver annars tyst över), okända namn i förhållande till omfånget,
olagliga drag prövade mot `legality.py`, och `regler:` som tvingar fram en
granskning när regeltexten ändras.

## 10. Vad det kostar

Cirka 250 rader utvärderare (tokenizer, parser, utvärdering mot ett namnområde)
plus inläsare. Ingen `eval`. Strukturen — vilka beslut som finns — stannar i
koden; filen får ändra tal, formler, undantag och spelrum, men inte lägga till
egna beslut.

## 11. Behålls från version 1

YAML, svenska nycklar, en sektion per beslut, profil och speltaktik i skilda
filer, namn som säger vad taktiken gör, kontroll vid inläsning, och att taktiken
gäller båda motorerna.

## Ändringar sedan version 1

1. Tabellen ersätts av formler; tabellen och begreppen `gränsfall` och
   `huvudval` utgår.
2. Talen flyttar in i filen, så `försiktighet` och `statistik` får tillbaka sin
   betydelse.
3. `spelrum` tillkommer, och standarden för LLM-spelare är `fritt` i stället för
   "bara två drag".
4. Avvikelsebokföring tillkommer som mått på hur väl en LLM följer en taktik.
5. Prompten blir en fil med `{spelstil}` som platshållare, så text och tal inte
   kan glida isär.

## Frågor jag vill ha synpunkter på

1. Blir uttrycksspråket för stort (ett halvt programspråk) eller för litet (kan
   inte uttrycka det man vill)? Min gräns: ingen tilldelning, inga funktioner,
   inga egna beslut.
2. `undantag` är en bakdörr. Ska den begränsas — max antal rader, inga nästlade
   villkor, ingen slump i villkoren?
3. Är gränsen "struktur i kod, tal och formler i fil" rätt?
4. Är `spelrum` rätt sätt att ge LLM:en frihet, eller borde friheten vara global
   i stället för per taktik?
5. Ska `nära` finnas från början, eller räcker `strikt` och `fritt`?
6. Profilens två hem: `roster.py` äger i dag namn, beskrivning och LLM-val; filen
   föreslås äga parametrarna. Vem äger vad?
