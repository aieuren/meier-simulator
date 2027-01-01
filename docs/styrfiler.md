# Styrfiler för Meier-simulatorn

**Status:** beslutad form, införd. Avsnitt 14 visar vad som byggdes.

## 1. Utgångspunkt

Styrfilerna är källan för **tal, taktikregler och beskrivning**. Formeln bor kvar i
koden. Att ändra ett tal i en fil ska ändra spelet, utan kodändring; att byta ut
själva räkneregeln är en kodändring, och det är avsiktligt.

| Filen äger | Koden äger |
|---|---|
| Talen som styr uträkningen | Hur talen kombineras (formeln) |
| Taktikreglerna, som prövas före formeln | Spelfakta: `vinst`, `förlust`, `vinstchans`, `styrka`, `nivå` |
| Beskrivningen, i ord | Ordningen mellan besluten |
| Profilens parametrar och taktikval | Reglerna, legaliteten, slumpen |

Skälet att formeln stannar i koden: den finns bara i en variant. Ett
uttrycksspråk för en enda formel kostar mer än det ger, och det kan växa till ett
programspråk som vi sedan måste underhålla. När en andra formel behövs är det
dags att ta frågan igen.

## 2. Fyra sorters filer

| Fil | Svarar på | Exempel |
|---|---|---|
| Spelare | Vem som sitter vid bordet: namn, beskrivning, och pekare till profil och speltaktik | `spelare/axel.yaml` |
| Profil | Vilka tal spelaren har | `profiler/grund.yaml` |
| Speltaktik | Vilka taktikens tal som styr, och taktikreglerna | `taktiker/default.yaml` |
| Prompt | Hur en LLM-spelare talar (bara LLM) | `prompts/profiler/cecilia.md` |

Spelarfilen pekar på de andra två, och pekarna är fria: två spelare kan dela
profil, och samma speltaktik kan spelas med olika tal. Profilen innehåller
därför ingen speltaktik.

Alla tre byts bara mellan serier, aldrig under en match eller en pågående serie.
Taktikens namn säger vad den gör (`default` är bastaktiken som nya taktiker
jämförs mot), inte vem som använder den.

## 3. Taktikfilen

```yaml
namn: default
spelregler: meier-2026-12
beskrivning: >
  Väger de tre svaren mot varandra och tar det som ger högst spelvärde.
  På sin egen tur säger spelaren vad tärningarna visar så länge det är lagligt,
  och bluffar bara när reglerna tvingar fram en höjning: då tar den minsta
  klivet, den billigaste lögnen.

antaganden:
  # Vad jag antar om bordet: hur ofta något händer där.
  synrisk_justering:            -0.54
  bluff_oppning:                 0.0

beteende:
  # Hur jag väger och hur mycket jag vinglar. Rattarna i formeln.
  avstå_titt_andel:              0.5
  annans_liv_vikt:               0.5
  synförsprång:                  0.26
  svaj_i_spelvärde:              0.15
  bluffkliv:                     minsta

taktikregler:
  # Bägaren tillbaka efter ett helt varv: jag vet om påståendet var sant.
  - om: jag sade påståendet och påståendet är falskt
    gör: syna
  - om: jag sade påståendet och påståendet är sant
    gör: slå
```

Alla talen har dagens värden som standard, så en fil som utelämnar ett tal
spelar som i dag. Flaggan `bluffkliv` har också ett standardvärde, och det är
`minsta`. Förmågorna `minne` och `förutseende` står inte här: de hör till
profilen, avsnitt 7, för de följer med personen och inte med sättet att spela.

Talen och reglerna står i tre listor, och ordningen mellan dem säger vad de är:
`antaganden:` är vad spelaren tror om bordet, `beteende:` är hur den väger,
vinglar och lägger en tvingad bluff, och `taktikregler:` är de färdiga svar som
går före formeln. `beteende:` är den enda listan som rymmer något annat än tal,
och det är flaggan.

## 4. Talen

Talen står i två block, efter vad de säger. **Antagandena** är spelarens tro om
bordet: hur ofta något händer där. **Beteendet** är rattarna i formeln: hur
spelaren väger och hur mycket den vinglar. Skillnaden är inte kosmetisk. Ett
antagande kan bli sant eller falskt och går att mäta mot facit; ett beteende är
en smak och går bara att jämföra mot andra smaker.

Vad ett tal betyder, vad det påverkar och hur det rör siffrorna står i
[spelaren.md](spelaren.md). Här står bara det filen måste innehålla.

| Tal | Block | Enhet | I dag | Koden | Rimligt |
|---|---|---|---:|---|---|
| `synrisk_justering` | antagande | andel | −0,54 | −1 till 1 | −0,8–1,0 |
| `bluff_oppning` | antagande | andel | 0,0 | 0–1 | 0–0,5 |
| `kliv_ett` | antagande | andel | 0,0 | 0–1 | 0,5–0,95 |
| `kliv_mellan` | antagande | andel | 0,0 | 0–1 | 0–0,3 |
| `kliv_stort` | antagande | andel | 0,0 | 0–1 | 0–0,2 |
| `klivvikt` | beteende | andel | 0,0 | 0–1 | 0–0,5 |
| `avstå_titt_andel` | beteende | andel | 0,5 | 0–1 | 0–1 |
| `annans_liv_vikt` | beteende | andel | 0,5 | över 0, högst 1 | 0,2–1,0 |
| `synförsprång` | beteende | liv | 0,26 | minst 0 | 0–2 |
| `svaj_i_spelvärde` | beteende | liv | 0,15 | minst 0 | 0–1 |

`kliv_ett`, `kliv_mellan` och `kliv_stort` är en kurva över höjningens storlek:
den som svarar får veta hur många steg över det förra påståendet det står, och
kurvan säger hur mycket det talar för bluff. De fyra klivtalen hör ihop men
ligger i olika block: kurvan är ett antagande om bordet, vikten ett beteende. Är
`klivvikt` noll används ingen av dem, och då spelar kurvan ingen roll.

**Koden** är den spärr som finns i dag. **Rimligt** är en ledtråd för den som
skriver en taktik, inte en spärr: taken följer av hur stora väntevärdena är och
flyttar upp när `annans_liv_vikt` höjs. Koden avvisar bara det som är meningslöst
i sig: negativa tal, andelar över 1, omkastade riskvärden och en motståndares liv
som väger noll.

## 5. Formeln, som koden äger

Skrivs här så att talen i filen går att tolka. `q` är tron att påståendet är
bluff, `nivå` är bordets eller motståndarens inlärda nivå, och `styrka` är
påståendets plats i ordningen (Meier = 1,0, lägst = 0,0).

```
försprång = synförsprång * (1 - försiktighet)   # hela talet vid 0, inget vid 1
q        = statistik * nivå + (1 - statistik) * tärningarna   # utan bedömning: q = tärningarna
f        = hur ofta påståendet är falskt enligt tärningarna   # 0 vid 31, 0,46 vid 62
p_nästa  = f * (1 + justering)                    # justering under 0: linjärt, 0 vid −1
         = f * (1 + justering * (1 - f))          # justering över 0: mot 1, aldrig förbi
p_*      = (p_nästa, p_nästa)                     # falskt respektive sant, samma tal
         = (p_nästa + förutseende * (1 - p_nästa),   # när nästa spelare satte påståendet
            p_nästa * (1 - förutseende))             # och hen har tittat
svaj     = likformig(-1, 1) * oförutsägbarhet * svaj_i_spelvärde   # en dragning per svar
```

De tre svaren värderas som spelarens eget spelvärde:

```
syna    = q * l_win - (1 - q) * l_lose + försprång + slumpmarginal
skicka  = p_sant * (1 - vinstchans) * l_lose * annans_liv_vikt
        - p_falskt * vinstchans * l_win
        + slumpmarginal
slå     = hållvärdet för den höjning som slå-valet avser       + slumpmarginal
```

Fyra saker som är lätta att få fel, och som därför står uttryckligen:

1. **Slumpmarginalen är en egen dragning per svar, och läggs alltid till.** Varje svar
   drar sitt eget tal ur samma fördelning. Ett gemensamt tal kan bara flytta
   hela fältet uppåt eller nedåt, aldrig avgöra mellan två svar; med ett tal var
   kan marginalen lyfta ett nästan lika bra svar förbi det bästa, vilket det än är.
2. **Höjningen som `slå` värderas mot följer `bluffkliv`.** Med `minsta` värderas
   slå alltid mot den minsta lagliga höjningen, med `tärning` mot ett tärningslikt
   påstående. Det påverkar både värdet av att slå och påståendet spelaren sedan
   säger, för det är samma väg som :meth:`decide_raise` tar.
3. **Att avstå titten följer samma flagga i båda lägena.** Chansen är
   `avstå_titt_andel * oförutsägbarhet`, och den gäller både när bägaren gått
   ett helt varv och när spelaren slår på någon annans påstående. Med
   standardtaktikens 0,5 och profilen 0,2 blir det 0,1, ett fall av tio; Davids
   `oberäknelig` har 0,9 och kommer med samma profil upp i 0,18. Det är
   taktikens tal gånger profilens, inte profilen ensam. Påståendet läggs sedan
   som `bluffkliv` säger. Den som öppnar en omgång har redan sett tärningarna
   och väljer inget.
4. **Bara nästa spelare kan fälla påståendet, och `förutseende` avgör hur mycket
   spelaren tar in av vad hen vet.** Den som skickar vidare lämnar ansvaret för
   påståendet till nästa spelare; synar någon längre fram är det hen som betalar.
   Antalet som sitter vid bordet räknas därför aldrig in. `synrisk_justering`
   flyttar antagandet om hur ofta nästa spelare synar, och grunden i antagandet är
   hur ofta påståendet är falskt enligt tärningarna. `förutseende` styr det som
   inte är sannolikhet: att nästa spelare är den som satte påståendet och, om hen
   tittat, synar ett falskt påstående alltid och höjer över ett sant. Ett pass från
   sista platsen är därför ett vad, inte en gratis väg ut, i den mån spelaren hör
   varningen. Höjningen som `slå` värderas mot sker utan titt, så där slår den
   grenen aldrig till.

### Flaggan `bluffkliv`

En tvingad bluffhöjning måste läggas någonstans. Flaggan väljer väg, och den är
inte ett tal: den säger *vilken* fördelning påståendet dras ur, inte hur mycket.
Den står därför i `beteende:` men har ingen rad i tabellerna.

| Värde | Vad en tvingad bluff blir | Priset |
|---|---|---|
| `minsta` | Den minsta lagliga höjningen, alltså den billigaste lögnen | Klivet avslöjar bluffen |
| `tärning` | Ett påstående ur tärningarnas egen fördelning över de lagliga påståendena, alltså samma fördelning som en ärlig höjning har | Ett högre falskt påstående synas oftare, så bluffen kostar fler liv |

Flaggan styr också slaget utan titt: den som skakar och inte tittar lägger sitt
påstående på samma sätt, så att ett slag utan titt inte går att skilja från ett
med. Oförutsägbarheten rör den inte alls — den styr slumpmarginalen i värderingarna och
chansen att avstå titten.

De fyra `kliv`-talen är den svarandes tro, inte höjarens regel. En spelare som vet
att motståndaren använder `tärning` har inget kliv att bedöma och ska sätta
`klivvikt` lågt; annars mäter spelaren en skillnad som flaggan har tagit bort.

Talens namn är tagna ur synarens perspektiv: `l_win` är vad synaren vinner och
`l_lose` vad synaren förlorar. I `skicka` bär spelaren själv påståendet, och
formeln vänder tecknet — därför är det viktigt att namnen säger vems liv det
gäller.


## 6. Taktikregler

En platt lista ovanpå formeln, för det formeln inte kan uttrycka:

```yaml
taktikregler:
  - om: liv är 1 och påståendet är 11
    gör: syna
```

Regler:

- `om:` är ett villkor av formen `namn operator tal`, sammanfogat med `och`.
  Operatorerna är `är`, `är inte`, `<`, `>`, `<=`, `>=`.
- `gör:` är draget som gäller när villkoret stämmer.
- Ingen nästning, ingen `eller`, ingen slump, ingen hänvisning till tärningarna.
- Listan läses uppifrån och ned, och **den första regeln som stämmer gäller**.
- Namnen är desamma som i underlaget för den beslutspunkten.
- En regel som ger samma svar som formeln redan ger är onödig och tas inte med
  som exempel.

### Kunskapen om det egna påståendet

När bägaren gått ett helt varv tillbaka vet spelaren själv om påståendet var
sant. Det är tre fakta, och de finns bara i den beslutspunkten:

| Faktum | Sant när |
|---|---|
| `jag sade påståendet` | alltid, i den beslutspunkten |
| `påståendet är falskt` | spelaren vet att det egna påståendet inte håller |
| `påståendet är sant` | spelaren vet att det håller |

Ett faktum skrivs som en mening, utan operator: `om: jag sade påståendet och
påståendet är falskt`. Utanför varvslutet är alla tre 0, för det är enda gången
spelaren vet något om sitt eget påstående.

**Formeln vet inget om det egna påståendet.** Det är avsiktligt: att syna sitt
eget falska påstående kostar inget, så det är en karaktär och inte en kalkyl. En
taktik som vill göra det måste säga det, och då säger den lika gärna båda fallen:

```yaml
taktikregler:
  - om: jag sade påståendet och påståendet är falskt
    gör: syna
  - om: jag sade påståendet och påståendet är sant
    gör: slå
```

Den andra raden ser onödig ut men är inte det. Utan den faller avgörandet
tillbaka på formeln, som räknar med tärningarnas bild och därför gärna synar ett
sant påstående — Meier är nästan alltid sant, men syns oftare än det håller.

En regel som säger `gör: slå` måste annars binda påståendet med
`påståendet är ...`, för slaget måste vara lagligt. Kravet faller bort när
villkoret är ett faktum ur listan ovan, för vid ett helt varv är slaget alltid
lagligt, även över Meier.

### Platsen i varvet

Den som ska svara sitter någonstans i varvet, och det syns vid bordet. Två namn
säger var:

| Namn | Sort | Sant när |
|---|---|---|
| `svar kvar i varvet` | tal | antal spelare mellan mig och den som satte påståendet, den senare inräknad. 1 betyder att ett pass fullbordar varvet |
| `den som satte påståendet tittade` | faktum | bägaren lyftes när påståendet lades |

```yaml
taktikregler:
  - om: svar kvar i varvet är 1 och den som satte påståendet tittade
    gör: syna
```

"Sist i varvet, och den som får bägaren vet vad den talar om — då synar jag
hellre än att betala." Ingen sannolikhet i meningen, och ändå exakt rätt beslut.

Att titta är att lyfta på bägaren, så det syns. Därför är `den som satte
påståendet tittade` offentlig information och inte en gissning — till skillnad
från motståndarens tärningar, som ingen ser förrän någon synar.

Båda namnen är 0 utanför svarsbesluten, där det inte finns någon plats att tala
om. De ger heller ingen frihet att slå: över Meier finns inget att höja, så en
regel med `gör: slå` måste binda påståendet även här.

## 7. Profilfilen och spelarfilen

En **profil** är en talkropp: fyra parametrar och två valfria förmågor. En
**spelare** är ett namn, en beskrivning och två pekare — en till profilen och en
till speltaktiken. Profilfilen vet därför ingenting om speltaktik, och
spelarfilen ingenting om talen.

### Profilfilen

```yaml
namn: Grundprofilen
beskrivning: >
  Baslinjen: allt på mitten utom oförutsägbarheten, och ingen vikt på
  motståndarbilden.

talen:
  försiktighet:          0.5   # hur dyrt det känns att förlora ett liv
  statistiktilltro:      0.5   # hur mycket jag litar på tärningarna framför bordet
  oförutsägbarhet:       0.2   # hur ofta jag gör något annat än det bästa draget
  motståndarprofilering: 0.0   # hur mycket jag väger in vad jag lärt mig om de andra
```

Några av profilerna, i ordningen försiktighet, statistiktilltro,
oförutsägbarhet och motståndarprofilering: `grund` `(0,5, 0,5, 0,2, 0)`,
`försiktig` `(0,8, 0,5, 0,2, 0,5)`, `bordsläsare` `(0,5, 0,2, 0,2, 0,8)`,
`oförutsägbar` `(0,5, 0,5, 0,8, 0,5)`. De övriga har egna skäl till sina tal och
står i `profiler/`.

Reglerna för filen:

- **Filnamnet är identiteten.** `profiler/grund.yaml` är profilen `grund`;
  spelarna pekar på nyckeln, och filen behöver ingen egen nyckel i koden.
- `namn` krävs. Det syns i gränssnittet och i loggen, men inte i spelet:
  modellen ser aldrig en annan spelares profilnamn.
- `talen:` är ett block med profilens fyra andelar, och alla fyra måste finnas.
  Ett block som finns ska vara komplett; det finns ingen ärvd standard.
- Namnen inuti blocket är en sluten mängd. Andelarna ligger mellan 0 och 1,
  `minne` anges i antal, och `true` avvisas som tal.
- `speltaktik` får inte stå här. Taktiken är ett val, och valet hör till
  spelarfilen; en profilfil som skriver `speltaktik` avvisas som okänd nyckel.

### Spelarfilen

```yaml
spelarnamn: Axel
beskrivning: >
  Grundtaktiken. Regelstyrd utan LLM, bedömer men använder inte bilden.
profil: grund
speltaktik: default
```

Reglerna för filen:

- **Filnamnet är identiteten.** `spelare/axel.yaml` är spelaren `axel`;
  registret bygger sökvägen ur nyckeln och filen behöver ingen egen nyckel.
- `spelarnamn` krävs, och namnen måste vara unika i registret. Det är det som
  avslöjar en fil som kopierats till fel namn. En **delad** profil är däremot
  ett giltigt val, så bara namnen prövas.
- `profil` krävs och är nyckeln till en fil i `profiler/`, utan `.yaml`.
  `speltaktik` är nyckeln till en fil i `taktiker/` på samma sätt, och utelämnad
  blir den `default`.
- Pekarna prövas när registret byggs, och felet namnger spelarfilen: en pekare
  till en profil som inte finns säger vilken spelare som pekade.
- **Valet av LLM hör inte hit** — det görs per serie, som `decide_with_llm` i
  `docs/agent-model.md`.

### Förutseendet och minnet

Två av de sex värdena är inte andelar: den som minns kort och den som tänker ett
steg längre tar det med sig vilken speltaktik hen än spelar. De står i
profilens block tillsammans med de fyra andelarna, men är valfria.

```yaml
talen:
  försiktighet:          0.5
  statistiktilltro:      0.5
  oförutsägbarhet:       0.2
  motståndarprofilering: 0.0
  förutseende:           0.0   # hur mycket av platsen som vägs in i passet
  minne:                 20    # hur många avslöjade påståenden bakåt bilden byggs på
```

| Förmåga | Enhet | I dag | Vad den betyder |
|---|---|---|---|
| `förutseende` | andel | 0,0 | Hur mycket av titten som vägs in i passet: att den som sitter efter kan veta om påståendet håller. 0 = antalet svarare räknas, men inte titten. Hela spannet är meningsfullt |
| `minne` | antal | hela serien | Hur många avslöjade påståenden bakåt motståndarbilden läses |

`minne` är ett antal och inte en andel, för andelen skulle kräva en definition av
andel av vad: bordets tak eller seriens längd. Antalet gör dessutom flytten från
taktiken beteendebevarande.

| Värde | Vad bilden bygger på |
|---|---|
| utelämnat | Allt som avslöjats i serien, alltså dagens beteende |
| ett tal | De senaste så många avslöjandena per motståndare |

Fönstret gäller bara **facit**, alltså de påståenden som avslöjats genom en syn.
Påståenden, svar och synutfall räknas fortfarande över hela serien: det är bordets
offentliga räkning, inte en tolkning av hur ärlig spelaren är. Ett påtvingat fullt
varv väger noll i båda fallen, se `REVEAL_WEIGHTS` i `meier/reading.py`.

Bordet håller som mest `MAX_RECENT_REVEALS` avslöjanden per spelare. Frågar en
profil efter fler får den allt som finns sparat. Noll och negativa tal avvisas:
en bild utan minne är inte samma sak som ingen bild. Båda är valfria;
utan dem gäller `förutseende` 0 och hela serien i minnet.

Filen har bytt form två gånger. 2026-12-21 flyttade de fyra talen in under
`profil:`, och 2026-11-26 delades filen: talen blev en egen profilfil och
spelaren fick två pekare i stället.

`statistiktilltro` gör ingenting när `motståndarprofilering` är 0: då finns
ingen `nivå` att blanda in, och `q` är tärningarna. Det gäller Axel och Berit,
och det ska stå i beskrivningen av parametern i stället för att upptäckas på
kuppen.

## 8. Promptfilen

```markdown
<!-- prompts/profiler/cecilia.md -->
Du undviker att förlora liv och synar helst när du är ganska säker.
{spelstil}
```

`{spelstil}` renderas ur parametrarna, så siffrorna i texten inte kan säga emot
siffrorna i profilen. Den fria texten kan fortfarande säga emot taktiken — den
risken går inte att stänga maskinellt, och därför är **taktikens beskrivning
rättelse**: står det olika, gäller taktiken. Regeltexten delas av alla promptar
och vaktas av ett test mot `legality.py`; de lagliga dragen genereras ur koden
och skrivs aldrig för hand.

## 9. Omfång per delsteg

Informationsregeln gäller varje **delsteg**, inte varje beslutspunkt. Vid slå
får valet att titta inte se tärningarna, men påståendet efteråt får det.

| Delsteg | Finns | Finns inte |
|---|---|---|
| Öppna omgången | `tärningarna`, `lagliga` | `påståendet` |
| Svara på påstående | `påståendet`, `vinst`, `förlust`, `vinstchans`, `styrka`, `nivå`, `liv`, `svar kvar i varvet`, `den som satte påståendet tittade` | `tärningarna` |
| Slå: titta eller inte | `påståendet`, `lagliga` | `tärningarna` |
| Slå: påståendet efteråt | `påståendet`, `lagliga`, `tärningarna` | — |
| Bägaren tillbaka: syna eller höja | `påståendet`, `vinst`, `förlust`, `vinstchans`, `styrka`, `nivå`, `liv`, `jag sade påståendet`, `påståendet är falskt`, `påståendet är sant` | `tärningarna` |
| Fullt varv: titta eller inte | `påståendet`, `lagliga` | `tärningarna` |
| Fullt varv: påståendet efteråt | `påståendet`, `lagliga` | `tärningarna` |

En taktikregel som nämner ett namn utanför delstegets underlag gör att filen
inte laddar. De tre sista namnen i sista raden är fakta (avsnitt 6): de är 0 i alla
andra delsteg.

## 10. Validering vid inläsning

Filen laddar inte om något är fel:

- Giltig YAML, och alla nycklar kända (ett stavfel får inte bli en tyst
  standard).
- Inga dubblettnycklar — PyYAML skriver annars tyst över den första.
- `antaganden` och `beteende` bara med kända namn, och bara tal. Ett tal som
  hör till fel block avvisas, så att filen inte kan ljuga om vad talet är.
- `taktikregler` med kända namn i delstegets underlag, kända operatorer, och ett
  drag som är lagligt i den beslutspunkten (prövat mot `legality.py`).
- `profil` och `speltaktik` i spelarfilen pekar på filer som finns; felet
  namnger spelarfilen som pekade.
- `spelregler:` jämförs med simulatorns egen version. Ändras regeltexten tvingas
  varje taktikfil granskas i stället för att tolkas tyst mot nya regler.

## 11. Spelrum: en serieinställning, inte en takegenskap

Hur mycket en LLM-spelare får bestämma själv hör till serien, på samma sätt som
valet av LLM. Samma taktik ska kunna köras med och utan frihet utan att filen
kopieras.

| Läge | Vad modellen ser | Vad det mäter |
|---|---|---|
| `ingen` (standard i dag) | bara de lagliga dragen | Dagens beteende. Ingen rekommendation alls. |
| `visa` | de lagliga dragen + taktikens rekommendation | Om en rekommendation hjälper eller stör |
| `följ` | samma som `visa`, med instruktionen att följa rekommendationen | Hur väl modellen följer en skriven taktik, när den inte tvingas |

`följ` är **ombedd, inte tvingad**. Tvingar motorn fram draget följer modellen
det per konstruktion, och då mäter läget ingenting. Ett läge `nära` (rekommendationen
plus drag inom en marginal) skjuts upp tills `visa` och `följ` är mätta.

## 12. Avvikelsen mäts i värde, inte i utfall

Varje LLM-beslut loggar rekommendation, valt drag och de två dragets värden.
Loggen har redan fälten `base` och `value` per alternativ. Skillnaden mellan
valt och rekommenderat drag är vad avvikelsen kostar i spelvärde — det går
att mäta direkt. Om avvikelsen sedan vann eller förlorade partiet går inte att
avgöra för ett enskilt drag, eftersom ingen vet vad som hade hänt annars.

## 13. Medvetet uppskjutet

Står i [att-gora.md](att-gora.md), som idéer bland de andra.

## 14. Vad som byggs nu

1. `meier/taktik.py`: `Tal`, `Taktik`, `Taktikregel` och inläsning med validering.
2. `taktiker/default.yaml` och `profiler/*.yaml` för spelarna, med dagens
   värden.
3. `roster.py` läser profilerna ur filerna. `uses_llm` stannar i koden.
4. `BasePolicy` tar emot talen i stället för att läsa modulkonstanter, och
   prövar taktikreglerna före formeln.
5. Tester: filens tal ger beslut för beslut samma som dagens konstanter;
   valideringen fångar stavfel, dubblettnycklar, okända namn och olagliga drag;
   en taktikregel slår igenom där den ska och inte annars.

Serieinställningen i avsnitt 11 byggs efteråt: den ändrar inget beteende i dag,
eftersom `ingen` är standard.

## 15. Ändringar sedan version 2

1. Inga uttryck i filen. Talen är tal; formeln bor i koden.
2. Slumpen in i alla tre formlerna, som **en** dragning per beslut.
3. Höjningen som slå värderas mot står på rätt plats: i värderingen, inte i
   påståendet efteråt.
4. Fullt varv utan titt får sitt påstående utskrivet.
5. `spelrum` flyttar från taktikfilen till serien, och `följ` är ombedd, inte
   tvingad.
6. `statistik` påstås inte få tillbaka någon betydelse: den gör inget när
   motståndarprofileringen är 0.
7. Underlaget gäller per delsteg.
8. Avvikelsen mäts i värde, inte i utfall.
9. Bägaren tillbaka är ett eget delsteg med två val, syna eller höja, och
   underlaget där bär de tre fakta om det egna påståendet (punkt 4).
10. Profilfilen har `spelarnamn` i stället för `namn`, de fyra talen i ett
    `profil:`-block, och ingen egen nyckel: filnamnet är identiteten
    (2026-12-21).

## 16. Ändringar sedan version 3

1. Nycklarna heter vad de är. `taktik:` blir `namn:`, `regler:` blir
   `spelregler:`, `undantag:` blir `taktikregler:` och `när:` blir `om:`. Ett
   undantag är en regel som alla andra, och ordet `undantag` sade inget om vad
   som hände när den slog till.
2. `tal:` delas i `antaganden:` och `beteende:`. Antagandena går att mäta mot
   facit; beteendet är en smak. Kurvan över klivet ligger i antagandena, vikten
   som ger den tyngd i beteendet.
3. Flaggan `bluffkliv` flyttar in i `beteende:`. Den hörde till talen hela tiden
   och stod bredvid dem utan att vara ett.
4. `min_bluff` och `min_sanning` blir tre fakta: `jag sade påståendet`,
   `påståendet är falskt` och `påståendet är sant`. De skrivs som meningar, för
   de är sanna eller falska och inte tal.
5. Formeln vet inte längre om det egna påståendet är sant. Att syna sitt eget
   falska påstående flyttar in i filen som en taktikregel, och varje taktik
   behöver båda riktningarna: syna det falska, slå det sanna. Annars synar
   formeln ett påstående som spelaren vet håller.
6. Ordet `omfång` blir `underlag` (2026-11-28). Det första var ett lån från
   programmeringen och drog tanken till kapslade block; det spelaren har att gå
   på är en annan sak.
7. Platsen blir läsbar i filen (2026-11-28): `svar kvar i varvet` och `den som
   satte påståendet tittade`. Båda syns vid bordet, och båda är 0 utanför
   svarsbesluten.
8. `förutseende` blir ett tal i `beteende:` (2026-11-28): hur mycket av platsen
   som vägs in i passet. Noll betyder att bara bordets synchans räknas, alltså
   värderingen som fanns innan platsen byggdes; ett betyder att platsen syns
   fullt ut. **Alla taktikfiler står på 0**, så formeln räknar ingen plats i dag.
   Platsen finns kvar i underlaget och kan fortfarande användas i en taktikregel.
9. Slumpmarginalen dras en gång per svar (2026-11-28), inte en gång per beslut. Förut
   fick `syna` och `slå` samma tal och `skicka` samma tal med omvänt tecken, så
   marginalen kunde aldrig avgöra mellan just syna och slå. Storleken är oförändrad.
   **Alla spelare med oförutsägbarhet över 0 spelar lite annorlunda**, så serier
   före och efter går inte att jämföra.
10. Spelaren får avstå titten också när den slår (2026-11-28). Förut tittade den
    alltid där, och kunde bara avstå när bägaren gått ett helt varv, trots att
    reglerna tillåter båda. Chansen är densamma i båda lägena. Påståenden utan
    titt blir vanligare, så serier före och efter går inte att jämföra.
11. `synförsprång_per_försiktighet` tas bort (2026-11-28). Försprånget är nu
   `synförsprång * (1 - försiktighet)`: hela talet vid försiktighet 0, inget vid
   1. Profilen säger hur mycket, taktiken vad fullt utslag betyder — samma
   uppdelning som `oförutsägbarhet` och `svaj_i_spelvärde`. `synförsprång` är därför
   dubbelt mot förut i alla åtta filerna, så spelet är oförändrat för en spelare
   med försiktighet 0,5. En fil som skriver in det borttagna talet avvisas.
12. `synchans_lägst` och `synchans_högst` heter nu `synrisk_lägst` och
    `synrisk_högst` (2026-11-26). Talet är risken att bli synad, alltså det som
    gör ett påstående dyrt att bära, inte en chans spelaren får. Bara namnet är
    nytt; värdena och formeln är desamma. En fil som skriver in de gamla namnen
    avvisas.

13. `minne` och `förutseende` flyttar från taktikfilen till profilen
    (2026-11-26). De är förmågor: den som byter speltaktik tar dem med sig, och
    de går inte att lära ut till någon annan. `minne` är kvar som **antal**, inte
    som andel, så flytten ändrar inget beteende. Taktiken `färskt` försvinner:
    den var `oberäknelig` med ett minne, och när minnet flyttade fanns ingen
    skillnad kvar. David och Johan delar nu `oberäknelig` och skiljs åt bara av
    profilens `minne`. En taktikfil som skriver in något av de två avvisas.

14. `slå` värderas med platsen (2026-11-26). Höjningen som ett slag leder till
    räknades förut med bordets medelvärde, så en spelare med `förutseende` över 0
    slog för ofta: de som sitter efter kan syna den nya höjningen. Nu får slaget
    samma plats som passet, och eftersom slaget sker utan titt mäts det med
    bordets synchans. Med `förutseende` 0 är spelet oförändrat, och alla profiler
    står på 0, så ingen serie före eller efter bytet skiljer sig.

13. `svaj_i_liv` heter nu `svaj_i_spelvärde` (2026-11-26). Enheten är
    oförändrad: talet mäts i liv, och enhetskolumnen säger `liv`. Det nya är
    ordet för **storheten**. Skälet är att det som jämförs är ett värde, inte
    ett antal liv: liv är spelets valuta, och spelvärdet är vad ett drag är värt
    i den. En fil som skriver `svaj_i_liv` avvisas som okänd nyckel.

15. `svaj` heter nu **Slumpmarginal för spelvärde** i text och gränssnitt
    (2026-11-26). Nyckeln `svaj_i_spelvärde` och enheten `liv` är oförändrade; det
    är ordet för storheten som byts, för att det ska gå att läsa raden i
    taktikfliken utan att gissa. En taktikfil som skriver `svaj` avvisas som
    okänd nyckel, som förut.

16. `synrisk_*` gäller en motståndare, och antalet svarare räknas alltid in
    (2026-11-26). Förut lästes talet som bordets chans, och antalet spelare nådde
    formeln bara genom `förutseende`. Nu är chansen att någon synar
    `1 - (1 - p) ** svar_kvar` för alla spelare, och `förutseende` styr bara om
    spelaren tar in att den sista kan ha tittat. Talens värden är samtidigt satta
    om till deklarerade antaganden i stället för siffror hämtade ur tidigare
    matcher: standard 0,05/0,45 och de sex andra taktikerna kring det.
    **Spelet ändras**, mest vid bord med fler än tre spelare, så serier före och
    efter går inte att jämföra. Axel svarar nu `slå` även på 32.
17. Profil och speltaktik är åtskilda (2026-11-26). Spelaren är en egen fil,
    `spelare/<nyckel>.yaml`, som pekar på en profil i `profiler/` och en
    speltaktik i `taktiker/`. Profilfilen bär bara talen, under `talen:`, och
    ingen speltaktik; en profilfil som skriver `speltaktik` avvisas som okänd
    nyckel. Talkroppar som var identiska delas nu: Axel och Berit pekar på
    `grund`, Helge och Inga på `optimum`, slumpspelarna på `slump`. Spelet är
    oförändrat — talen och taktikerna är desamma, bara filerna är det inte.

## 18. Öppna frågor

Står i [att-gora.md](att-gora.md): **Villkor på fler saker i taktikreglerna** och
**Ska `spelregler:` vara en daterad etikett eller en hash av regeltexten?**. Hänvisa
till punktens namn, inte till numret — numren flyttar när en punkt byggs.

17. `synrisk_lägst` och `synrisk_högst` ersätts av `synrisk_justering`
    (2026-11-26). Risken att bli synad följer nu tärningarna — hur ofta
    påståendet är falskt — och justeras med ett tal mellan −1 och 1. Noll lämnar
    kurvan vid tärningarna, −1 betyder att ingen någonsin synar, och positiva tal
    lyfter den mot 1 men aldrig förbi. Antalet svarare räknas inte längre in, för
    bara nästa spelare kan fälla påståendet. Startvärdena är satta så att Meier
    synas som förut: −0,54 i `default`, −0,59 i `beräknande`, `listig` och
    `tålmodig`, −0,48 i `kallhamrad` och `oberäknelig`, −0,33 i `misstänksam`.
    Slumpspelarna drar mellan −0,8 och 1,0, alltså aldrig lägre än att någon kan
    syna. **Spelet ändras** vid nästan alla andra påståenden än Meier, så serier
    före och efter går inte att jämföra. Axel synar fortfarande först från 63, men
    slår nu även på 42 och 41. En fil som skriver in något av de gamla talen
    avvisas som okänd nyckel.
