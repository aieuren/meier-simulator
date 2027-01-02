# Styrfiler för Meier-simulatorn

**Status:** den form filerna har i dag. Historiken bakom den står i
git-historiken, och idéer står i [att-gora.md](att-gora.md).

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
programspråk som vi sedan måste underhålla.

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

Alla talen har standardvärden, desamma som i `taktiker/default.yaml`, så en
fil som utelämnar ett tal spelar som bastaktiken. Flaggan `bluffkliv` har också
ett standardvärde, och det är `minsta`. Förmågorna `minne` och `förutseende` står inte här: de hör till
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
   spelaren tar in av vad hen vet.** Den som skickar vidare tar över ansvaret för
   påståendet; synar någon längre fram är det bäraren som betalar, alltså den som
   skickade vidare sist.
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
| `förutseende` | andel | 0,0 | Hur mycket av titten som vägs in i passet: att nästa spelare kan veta om påståendet håller. 0 = nästa spelare behandlas som alla andra. Hela spannet är meningsfullt |
| `minne` | antal | hela serien | Hur många avslöjade påståenden bakåt motståndarbilden läses |

`minne` är ett antal och inte en andel, för andelen skulle kräva en definition av
andel av vad: bordets tak eller seriens längd.

| Värde | Vad bilden bygger på |
|---|---|
| utelämnat | Allt som avslöjats i serien, alltså standarden |
| ett tal | De senaste så många avslöjandena per motståndare |

Fönstret gäller bara **facit**, alltså de påståenden som avslöjats genom en syn.
Påståenden, svar och synutfall räknas fortfarande över hela serien: det är bordets
offentliga räkning, inte en tolkning av hur ärlig spelaren är. Ett påtvingat fullt
varv väger noll i båda fallen, se `REVEAL_WEIGHTS` i `meier/reading.py`.

Bordet håller som mest `MAX_RECENT_REVEALS` avslöjanden per spelare. Frågar en
profil efter fler får den allt som finns sparat. Noll och negativa tal avvisas:
en bild utan minne är inte samma sak som ingen bild. Båda är valfria;
utan dem gäller `förutseende` 0 och hela serien i minnet.

`statistiktilltro` gör ingenting när `motståndarprofilering` är 0: då finns
ingen `nivå` att blanda in, och `q` är tärningarna. Så spelar Axel och Berit,
vars profiler har noll i profilering.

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
