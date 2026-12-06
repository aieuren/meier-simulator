# Speltaktik som fil

Förslag, 2026-12-04. Inget av detta är infört.

## Syfte

Det ska gå att välja en speltaktik bland flera, till exempel för Axel, utan att
ändra kod. En speltaktik ska vara en textfil som en människa kan förstå och
ändra, och som simulatorn kan tolka exakt, med eller utan LLM.

## Profil och speltaktik

| Fil | Svarar på | Var den bor |
|---|---|---|
| Profil | Vilka värden just den här spelaren har, och vilken speltaktik hon följer | `profiler/<namn>.yaml` |
| Speltaktik | Vad spelaren gör i varje läge | `taktiker/<namn>.yaml` |

- En **profil** är de fyra parametrarna plus en hänvisning till en speltaktik.
  Parametrarna hör till profilen och ligger utanför speltaktiken. Alla profiler
  har alla fyra parametrar, även när taktiken inte använder dem.
- En **speltaktik** skriver ut vad spelaren gör i varje läge. Taktikens namn
  säger vad den gör, inte vem som använder den: `syna-högt`, inte `axel`.
- Flera profiler kan följa samma speltaktik.

Profil och speltaktik byts bara mellan serier, aldrig under en match eller en
pågående serie.

## Format: YAML

- YAML går att läsa och ändra för hand, tillåter kommentarer och svenska
  nycklar, och ger tydliga felmeddelanden med radnummer.
- JSON kräver citattecken och kommatecken överallt och saknar kommentarer.
- Markdown har ingen fast struktur. Vi skulle behöva hitta på egna regler för
  tolkningen, och ett stavfel kan ge ett tyst feltolkat drag.
- TOML ingår i Python, men nycklar med å, ä och ö måste stå inom citattecken.

Nackdelar med YAML: beroendet `pyyaml`, att indragen måste vara rätt, och att
vissa ord (`yes`, `no`) tolkas som sant och falskt. En schemakontroll vid
inläsningen tar hand om det.

## Beslutspunkterna

En speltaktik måste ge ett svar i varje beslutspunkt. Den får bara bygga på det
spelaren vet.

| Beslutspunkt | Spelaren vet | Lagliga val |
|---|---|---|
| Öppna omgången | sina tärningar | vilket påstående som helst, även lägre än tärningarna visar |
| Svara på påstående | påståendet, inte tärningarna | syna, slå, skicka vidare (mot Meier finns inget slå) |
| Slå | först inget, sedan tärningarna om hon tittar | titta eller inte, sedan ett strikt högre påstående |
| Fullt varv | sitt eget påstående | som vid slå; är påståendet Meier finns inget val |

Reglerna tillåter bluff nedåt både när man öppnar och när man slår. Formatet
ska kunna uttrycka det, även om en viss taktik inte använder det.

## Så följs en speltaktik

Taktiken räknar inget. Den säger vad spelaren gör.

- **Svara på påstående:** varje påstående står under exakt ett drag, som är
  huvudvalet.
- **Gränsfall:** ett påstående där ett annat drag är nästan lika bra. Gränsfallet
  anger vilket drag det är.
- **Intervall** som `63-42` följer poängordningen, inte talens storlek:
  21, 11, 22, 33, 44, 55, 66, 65, 64, 63, 62, 61, 54, 53, 52, 51, 43, 42, 41, 32, 31.
- **Uttryck för påståenden:**
  - `det tärningarna visar`
  - `minsta höjning` – det lägsta påstående som är strikt högre än det som ligger
  - `det tärningarna visar, annars minsta höjning` – säg det tärningarna visar
    om det är lagligt, annars minsta höjning

**Parametrar**

| Parameter | Betydelse |
|---|---|
| Oförutsägbarhet | Hur ofta spelaren tar gränsfallets drag i stället för huvudvalet. 0,2 betyder ungefär var femte gång. |
| Försiktighet | Används inte. |
| Statistik | Används inte. |
| Bedömningsförmåga | Används inte. |

## Exempel

### Speltaktik: `taktiker/syna-hogt.yaml`

```yaml
taktik: syna-högt
beskrivning: >
  Synar höga påståenden, tar över låga. Undantag: 11 skickas vidare,
  för en förlorad syn där är oftast Meier och kostar två liv.
  Bluffar bara när regeln tvingar.

öppna omgången: det tärningarna visar

svara på påstående:
  syna:          [21, 22-65]
  skicka vidare: [11, 64-42]
  slå:           [41-31]

gränsfall:        # nästan lika bra som ett annat drag
  11:    syna
  22:    skicka vidare
  65:    skicka vidare
  64:    syna
  63-42: slå
  41-31: skicka vidare

slå:
  titta: alltid
  påstå: det tärningarna visar, annars minsta höjning

fullt varv:
  titta: alltid
  gränsfall: påstå utan att titta, minsta höjning
```

### Profiler: `profiler/axel.yaml` och `profiler/berit.yaml`

```yaml
profil: axel
försiktighet: 0.5
statistik: 0.5
oförutsägbarhet: 0.2
bedömningsförmåga: 0
speltaktik: syna-högt
```

```yaml
profil: berit
försiktighet: 0.5
statistik: 0.5
oförutsägbarhet: 0.2
bedömningsförmåga: 0
speltaktik: syna-högt
```

Axel och Berit har samma profil. Det enda som skiljer dem är att Berit spelar
med LLM. Valet av LLM hör till rollen och serien, inte till profilen.

## Spelinstruktion

Simulatorn sätter ihop profil och speltaktik till en instruktion som en
människa kan följa. Samma text går till LLM:en.

> **Så spelar du – profil axel, speltaktik syna-högt**
>
> - **Öppna omgången:** säg det tärningarna visar.
> - **Svara på påstående:** syna 21 och 22–65. Skicka vidare 11 och 64–42.
>   Slå 41–31.
> - **Gränsfall** (11, 22, 64, 65 och 63–31): ungefär var femte gång gör du
>   gränsfallets drag i stället.
> - **Slå:** titta alltid, säg det tärningarna visar, annars minsta höjning.
> - **Fullt varv:** titta. Ungefär var femte gång påstår du i stället minsta
>   höjning utan att titta.
>
> *Försiktighet, statistik och bedömningsförmåga används inte av den här
> taktiken.*

## LLM-spelare

- Tillåtna drag i ett läge är huvudvalet och, om det finns, gränsfallets drag.
  Allt annat avvisas, även om det är lagligt enligt reglerna.
- Finns bara ett tillåtet drag behövs inget anrop.
- Gränsfallen är där LLM:en har ett verkligt val. En LLM slår inte tärning, så
  hur ofta den väljer gränsfallets drag går inte att styra i det enskilda
  draget. Det mäts i stället över serien.
- Prompten innehåller bara de parametrar som taktiken använder. Annars kan
  profilen i ord ("hög försiktighet") säga emot taktiken.
- Hela taktiken ligger i systemprompten, eftersom den är densamma hela serien.
  Varje beslut visar dessutom raden som gäller just då.

Får Axel och Berit samma taktik mäter jämförelsen mellan dem hur väl en LLM
följer en skriven taktik, och vad den gör där taktiken ger utrymme.

## Kontroller vid inläsning

Är något fel startar inte serien.

- Filen är giltig YAML och följer schemat för speltaktiker.
- Varje påstående står under exakt ett drag i varje beslutspunkt.
- Inga olagliga drag, till exempel att slå mot Meier. Kontrollen görs mot
  `legality.py`.
- Gränsfallets drag skiljer sig från huvudvalet.
- Inga villkor bygger på sådant spelaren inte vet. När spelaren svarar på ett
  påstående får inget villkor nämna tärningarna.
- Uttryck som inte alltid går att följa har en reserv. "Två steg över 11" finns
  inte, eftersom bara Meier ligger över 11.

## Villkor framåt

Första versionen har inga villkor. Senare kan en taktik få bero på sådant som
är offentligt under ett parti:

- **Egna liv.** Med ett liv kvar spelar Meiers dubbla kostnad ingen roll, och
  skälet att skicka vidare 11 försvinner.
- **Antal spelare kvar.** Med två spelare blir *skicka vidare* samma sak som ett
  fullt varv direkt, och motståndaren måste höja.
- **Om den som påstod tittade.**

Varje villkor gör taktiken större. Tre värden för liv och fyra för antal
spelare ger tolv gånger så många rader. Bilden av motståndarna ingår inte, för
den hör ihop med parametern bedömningsförmåga.

## Följder och öppna frågor

- **Axel ändras lite.** I dag varierar han olika mycket i olika gränsfall, från
  2 % till 46 %, eftersom det beror på hur nära värdena råkar ligga i
  `BasePolicy`. Med `syna-högt` varierar han lika ofta i alla gränsfall. Det är
  ett beslut, inte en bieffekt av koden.
- **Dagens Axel räknar** fram sina drag (`BasePolicy`) i stället för att följa
  en skriven taktik. `syna-högt` ersätter den uträkningen. Behövs en räknande
  taktik igen får den beskrivas för sig.
- **`begrepp.md` och `agent-model.md` §9.1** säger att en speltaktik är "mallen
  och dess tal". Med det här förslaget är en speltaktik en fil som skriver ut
  vad spelaren gör, och parametrarna ligger i profilen. Båda behöver skrivas om,
  och ordet mall utgår.
- **Statistik påverkar inte dagens Axel.** Utan bedömning blandar koden
  utgångsvärdet med sig självt, och blufftron blir 0,4 hur som helst.
- **`begrepp.md`** behöver nya rader, till exempel gränsfall, huvudval,
  och spelinstruktion.
- **Prompttexten för slå** i `strategic.py` säger "skaka bägaren utan att
  titta". Enligt reglerna får man titta när man slår, och LLM:en får frågan om
  att titta direkt efteråt.

## Bilaga: hur `syna-högt` togs fram

Kategorierna kommer från en körning av dagens `BasePolicy` med Axels
parametrar och utan brus. Gränsfallen är de lägen där bruset (oförutsägbarhet
0,2, alltså högst ±0,03 liv) gjorde att ett annat drag valdes i mer än några få
procent av 20 000 körningar.

Varför 11 skickas vidare men 22 synas: om spelaren synar 11 och förlorar har
tärningarna visat 11 eller Meier, och Meier är två tredjedelar av de fallen. En
förlorad syn kostar då i snitt 1,67 liv. Mot 22 är Meier hälften av förlustfallen,
och en förlorad syn kostar 1,5 liv. Utan Meiers dubbla kostnad synar spelaren
både 11, 22 och 33.
