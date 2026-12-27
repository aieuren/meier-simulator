# Teknisk spec: agentmodell för Meier-simulatorn

Status: fas 1 avtalad (deterministisk policy-kärna + BASE). CFR är en senare
fas och ingår inte här.

---

## BASE i korthet

BASE är spelets fasta måttstock — en motståndare som alltid spelar likadant:
lugn, nykter och utan minne. Hon har ingen egen profil, bedömer ingen enskild
spelare och ändrar sig aldrig. Hon har bara en enda fast gissning om hur ofta
folk i allmänhet bluffar.

Varje gång det är hennes tur väger hon två saker: hur sannolikt draget är att
hjälpa henne överleva, och hur stor risken är att hon åker ut direkt. Hon tar
det drag som väger tyngst, men är rädd om sina liv — ett drag som kan kosta ett
liv måste vara klart bättre än alternativen för att hon ska våga.

De fyra situationerna:

1. Hon ser tärningarna och påstår. Oftast påstår hon precis det tärningarna
   visar — det är säkert, för synar någon förlorar den som synade. Bara en
   tillräckligt billig högre bluff tar hon.
2. Hon slår utan att titta. Eftersom hon inte vet vad tärningarna visar tar
   hon minsta tillåtna höjning. Är hon oförutsägbar kan hon ta ett större kliv.
3. Hon svarar på ett påstående. Hon synar om chansen att vinna är tillräckligt
   stor, annars skickar hon vidare. Ett Meier-påstående synar hon alltid, annars tar
   omgången aldrig slut.
4. Hon tvingas höja. Hon väljer mellan att titta (och kunna påstå nära
   sanningen) eller påstå utan att titta (och dölja information).

Det viktigaste: hon gör alltid exakt samma sak i samma läge. Slumpen finns bara
i tärningarna, aldrig i hennes beslut.

Hon är inte bäst, och det är meningen. Hon är en referens som de andra slår
genom att lägga till sådant hon inte har: en egen profil, bedömning av
motståndare och anpassning. Kravet på henne är att taktiken saknar
LLM, inte att varje drag är reproducerbart ner på slumpnivå.

---

Målet är att kunna mäta vilka taktiker som vinner Meier, både speltekniskt
och mot motståndare med olika beteende. Därför är besluten LLM:ens och
reglerna kodens: modellen väljer fritt bland de lagliga dragen, och koden avgör
vilka drag som är lagliga. Ingen av dem gör den andras jobb.

Grundidén bygger på opponent modeling: en agent uppskattar motståndarens
beteende ur observerade handlingar och anpassar sitt val därefter
[Borghetti et al., 2009]. För LLM-agenter är strukturerade prompts med
spelregler, observation, historik och tillåtna drag en etablerad metod för att
göra besluten tolkbara och körbara [Suspicion-Agent, 2023].

---

## 1. Grundmodell

```
Agent = LLM som spelar en person (caution, statistics, unpredictability, reading)
```

| Parameter | Intervall | Betydelse |
|---|---:|---|
| `caution` | 0–1 | Hur gärna agenten undviker risk. Hög försiktighet höjer tröskeln för att syna |
| `statistics_trust` | 0–1 | Hur mycket tärningarna väger mot bordets bild. Ett ger bara tärningarna, noll bara bilden |
| `unpredictability` | 0–1 | Hur mycket agenten varierar sitt spel för att vara svår att genomskåda |
| `opponent_profiling` | 0–1 | Hur mycket motståndarnas tidigare beteende får styra |

Parametrarna är underlag för en profil, inte indata till en formel. De
beskriver hur en människa brukar spela, och beskrivningen går in i prompten
(`meier/agents/profile_text.py`). Modellen får sedan spela som den personen.

Bluffandet är **inte** en parameter. I Meier måste den som slår alltid höja över
det som står, så en del påståenden blir bluffar vad spelaren än vill. Bluffen är
ett nödvändigt ont i spelet, inte en egenskap hos profilen att skruva på.

Det är en medveten ändring. En tidigare version lät `BasePolicy` räkna fram
draget ur parametrarna och lät LLM:en formulera repliken. Då blev varje spelare
samma algoritm med olika konstanter. Nu är måtten ett *underlag* — något att
simulera en verklig spelare med — och inte en dom över vad som är rätt drag.

### Ansvarsfördelning (lager)

| Lager | Ansvar | Deterministiskt? |
|---|---|---|
| **Regler** (`meier/legality.py`) | Räknar upp lagliga drag, avvisar olagliga | **Ja** |
| **Profiltext** (`meier/agents/profile_text.py`) | Beskriver profilen i ord | **Ja** |
| **Sekreterare** (`meier/opponents.py`) | Bokför offentligt spel i siffror | **Ja** |
| **Bedömare** (`meier/agents/reader.py`) | **LLM:en** tolkar siffrorna → motståndarprofil | Nej (profilen) |
| **Spelaren** (`meier/agents/strategic.py`) | **LLM:en väljer drag** bland de lagliga | Nej |

Tre saker hålls isär:

1. Reglerna — vilka påståenden och svar som är lagliga. Koden äger dem, och ett
   olagligt svar från modellen når aldrig bordet. Modellen får tre försök med
   besked om felet. Sedan avbryts matchen; det finns ingen reservpolicy.
2. Profilen — vem spelaren är, i ord. Parametrarna blir en människa
   att spela som, inte en tabell att räkna ur.
3. Beslutet — vad spelaren gör. Det är modellens.

Repliken — raden spelaren "säger" — är däremot inte modellens. Den byggs
lokalt ur draget (`StrategicAgent._say` och `_say_action`), så att modellen bara
behöver ta fram påståendet eller svaret. Modellen får alltså aldrig hitta på vad
spelaren säger, och ett JSON-svar med `"line"` ignoreras. Det håller repliken
kort, förutsägbar och fri från påhittade termer.

Konsekvensen är praktisk: en match kan köras utan LLM (`--no-llm`). Då spelar
varje roll som **regelspelare** med `BasePolicy`, som väljer bland samma lagliga
drag. Det är ett uttalat val, inte en reservväg. `axel` är alltid regelspelare;
de andra rollerna blir det bara när man ber om det.

Brytarna är två, för att de mäter två olika saker. `decide_with_llm` styr vem som
fattar besluten, `read_with_llm` vem som bedömer motståndarna. Sekreterarens
aritmetik kan alltså räkna bilden åt en spelare som fortfarande väljer drag med
modellen, och modellen kan bedöma åt en regelspelare. I webgränssnittet syns de som
två kryssrutor, av som standard; CLI:t har `--no-llm` (båda av) och
`--rules-decide` (bara besluten av).

Skillnaden är viktig för mätningen. En LLM-spelare som inte svarar avbryter
matchen, för då vet vi att siffrorna kommer från modellen. Regelspelaren är
däremot en referens: kravet på Axel är att taktiken inte innehåller någon LLM —
inte att varje drag är reproducerbart in i minsta slumpval.

---

## 2. Målet: förväntad överlevnad

Meier har inga poäng per steg. Det finns bara liv. Formeln

```
värde = E[poäng nästa steg] − λ · P(omedelbar utslagning)      ← FEL
```

är därför fel och används inte. Målet är i stället:

```
värde(drag) = förväntade kvarvarande liv för agenten efter draget
              − risk_vikt · P(agenten slås ut av draget)
```

- `E[kvarvarande liv]` är beräkningsbart ur den exakta sannolikhetsmodellen
  (avsnitt 3) och ställningen.
- `P(utslagning)` är sannolikheten att draget leder till att agenten förlorar
  sina sista liv. Den viktas av `caution`: högre `caution` höjer tröskeln för att
  ta en chans.

`E[kvarvarande liv]` är en approximation av vinstsannolikhet. Att beräkna
vinstsannolikhet exakt kräver att man modellerar hela resten av matchen
(framtida motståndare, framtida tärningar). Det är en senare förbättring; fas 1
använder förväntade liv, vilket är monotont relaterat till överlevnad.

Samma skala ligger bakom spelvärdet: när en spelare väger tre svar mot varandra
är det förväntade överskottet i den skalan som kallas spelvärde. Att förlora ett
eget liv är −1, och någon annans liv väger `annans_liv_vikt`.

---

## 3. Exakt sannolikhetsmodell

Tärningarna är avlånga. `rules.FACE_WEIGHTS` ger vikten per sida 1–6, och
vikterna räknas fram ur sidans rymdvinkel.

### 3.0 Rymdvinkeln

`DIE_ELONGATION` är tärningens längd delad med dess bredd: 1,3 mot 1,0.
Vikterna sätts efter hur stor rymdvinkel varje sida täcker från tärningens
masscentrum. Det är den vanligaste modellen för en kropp som kastas
slumpmässigt: sidorna ligger på olika avstånd från centrum, och en yta längre
bort täcker en mindre rymdvinkel och blir mindre sannolik.

För en rektangel med halva sidorna `a` och `b` på avståndet `d` är rymdvinkeln

```
Ω = 4·atan( a·b / (d·√(a² + b² + d²)) )
```

Ändytorna (1, 2) är `w` gånger `w` och ligger `L/2` från centrum. Långytorna
(3–6) är `w` gånger `L` och ligger `w/2` från centrum. Med `w` = 1 och `L` = 1,3
blir förhållandet mellan en långsida och en ändyta 1,5620. Vikterna är
normaliserade så att de summerar till 1.

Att areamodellen ger 1,3 rakt av är frestande enkelt, men den underskattar hur
mycket längden spelar in. Rymdvinkeln är den modell som gäller här.

| Modell | Vikt 3–6 / 1–2 | P(21 Meier) |
|---|---:|---:|
| Kub | 1,000 | 5,56 % |
| Area | 1,300 | 3,86 % |
| Rymdvinkel (koden) | 1,562 | 2,94 % |

Kuben är med bara som jämförelse: den visar hur mycket formen flyttar
sannolikheterna. Koden använder rymdvinkeln.

Vad vi inte vet: om Meiers faktiska tärningar har exakt längd 1,3. Vikterna
härleds ur `DIE_ELONGATION` i `meier/rules.py`, så en annan längd slår igenom
överallt utan att någon tabell behöver röras.

Sannolikheten för ett utfall `v` (ett av de 21 talen) är

```
P(v) = Σ_{a,b : read_dice(a,b)=v}  w_a · w_b  /  (Σ w)²
```

Detta är exakt (inte skattat) och räknas en gång vid import. Tabellen
(`meier/policy.py`) är alltså en härledd konstant, inte en kalibrerad gissning.

### 3.1 Nyckeltabeller

`P(shown ≥ B)` är sannolikheten att tärningarna visar minst `B`. Om
någon synar påståendet `B` gäller: synaren förlorar när `shown ≥ B`, annars
förlorar den som bär påståendet. `L_win(B)` / `L_lose(B)` är förväntat antal liv
som förloras i vardera utfallet (Meier kostar dubbelt, på båda sidor).

| påstående | P(shown ≥ B) | L_win(B) | L_lose(B) | q*(B) |
|---|---:|---:|---:|---:|
| 21 – Meier | 0.0294 | 2.000 | 2.000 | 0.500 |
| 11 | 0.0441 | 1.000 | 1.667 | 0.625 |
| 22 | 0.0588 | 1.000 | 1.500 | 0.600 |
| 33 | 0.0947 | 1.000 | 1.311 | 0.567 |
| 44 | 0.1305 | 1.000 | 1.225 | 0.551 |
| 55 | 0.1664 | 1.000 | 1.177 | 0.541 |
| 66 | 0.2023 | 1.000 | 1.145 | 0.534 |
| 65 | 0.2740 | 1.000 | 1.107 | 0.525 |
| 64 | 0.3457 | 1.000 | 1.085 | 0.520 |
| 63 | 0.4174 | 1.000 | 1.070 | 0.517 |
| 62 | 0.4634 | 1.000 | 1.063 | 0.515 |
| 61 | 0.5093 | 1.000 | 1.058 | 0.514 |
| 54 | 0.5810 | 1.000 | 1.051 | 0.512 |
| 53 | 0.6527 | 1.000 | 1.045 | 0.511 |
| 52 | 0.6987 | 1.000 | 1.042 | 0.510 |
| 51 | 0.7446 | 1.000 | 1.039 | 0.510 |
| 43 | 0.8163 | 1.000 | 1.036 | 0.509 |
| 42 | 0.8622 | 1.000 | 1.034 | 0.508 |
| 41 | 0.9082 | 1.000 | 1.032 | 0.508 |
| 32 | 0.9541 | 1.000 | 1.031 | 0.508 |
| 31 | 1.0000 | 0.000 | 1.029 | 1.000 |

Två saker att lägga märke till:

- Låga påståenden (54 och nedåt) är dyra att syna. `L_lose` ≈ 1,05 och
  `q*` ≈ 0,51: synaren måste tro att den som bär påståendet bluffar mer än
  hälften av gångerna för att synen ska löna sig.
- Meier är speciellt. `q* = 0,50` och båda sidor kostar 2 liv. Att syna Meier är
  break-even redan vid q = 0,5, eftersom dubbelstraffet slår åt båda håll.

---

## 4. De fyra besluten

Detta är kärnan, och den punkt där den ursprungliga specen var fel: agenten
ser inte alltid sina egna tärningar. Informationstillgången skiljer sig mellan
besluten.

| # | Beslut | Ser agenten sina tärningar? | Metod i koden |
|---|---|---|---|
| 1 | **Första påståendet** | **Ja** (tittat i smyg) | `announce()` |
| 2 | **Slå** (mot ett påstående) | **Nej** — nytt, stängt slag | `announce_unseen()` |
| 3 | **Syna / skicka** | **Nej** — har inte tittat | `decide()` |
| 4 | **Fullt varv utan syn** | **Väljer själv**: titta eller inte titta | `announce_full_lap()` |

### Beslut 1 — Första påståendet (ser tärningarna)

Agenten ser `shown` och ska säga ett påstående. Alla 21 utfall är lagliga, och en
LLM-spelare får hela listan och väljer ur den. Regelspelaren gör ett fast val:

```
bästa_bud = shown                    om shown är lagligt
bästa_bud = minsta lagliga höjning   annars
```

Den säger alltså vad tärningarna visar, och höjer bara när ett högre påstående
redan ligger. Ett lägre påstående är lagligt men används inte av regelspelaren.

Bluffen är inte en parameter, och grundtaktiken bluffar inte frivilligt. En
bluff uppstår bara när ett högre påstående redan ligger och tärningarna inte
täcker det: då tvingar regeln fram en osann höjning. Förr vägdes en frivillig bluff mot det sanna påståendet med konstanten
`BLUFF_GAIN`. Den är borttagen, eftersom den byggde på antagandet att en bluff som
står obesvarad är värd mer än en sanning som står obesvarad.

### Beslut 2 — Slå (får titta, väljer själv)

Spelaren skakar en ny bägare. Reglerna låter spelaren **lyfta på locket och titta**
på sina egna tärningar innan den påstår, och det är det normala. Det nya påståendet
måste vara strikt högre än det förra, vad tärningarna än visar.

Att avstå från att titta är ett eget val och hör till fintaktiken. Spelaren vet
då inte vad tärningarna visar, men påståendet går inte att genomskåda, och en syn
går ändå hem om tärningarna visar påståendet eller högre. I den här maskinen är
det `unpredictability` som får en profil att ibland välja bort titten, och
chansen är `avstå_titt_andel * oförutsägbarhet` — samma tal som vid ett fullt
varv, se beslut 4. Att avstå är alltså inte förbehållet den som får bägaren
tillbaka.

Den som öppnar en omgång har redan sett tärningarna när den säger sitt första
påstående, så där finns ingen titt att avstå från.

Beslutet delas därför i två, i den här ordningen:

1. **Titta eller inte?** `decide_shake`, som frågar `avstår_titten` — samma
   dragning som vid ett fullt varv.
2. **Vad sägs?** Har spelaren tittat går frågan till `decide_claim`, som får de
   sedda tärningarna. Har den avstått går frågan till `decide_raise`, som inte får
   dem.

`decide_raise` lägger påståendet på den minsta lagliga höjningen, som är
säkrast när nivån är okänd (minst chans att tärningarna visar lägre). En
oförutsägbar agent hoppar ibland högre ändå, just för att den inte ska gå att
genomskåda: en motståndare som vet att påståendet alltid är det minsta kan
planera efter det.

```python
steps = rng.randint(1, len(higher) − 1)   # bara om rng.random() < unpredictability
new_bid = higher[−(steps + 1)]            # 0 steg = minsta höjningen
```

Skilj detta från `decide_claim`, där spelaren *har* sett tärningarna. Där säger
spelaren vad tärningarna visar. Är det inte lagligt, för att ett högre påstående
redan ligger, måste den höja ändå: det är en tvingad bluff, och hur den läggs
står i avsnittet nedan.

### Trolig höjning — storleken ska inte avslöja handen

Utan den troliga höjningen är storleken på höjningen ett öppet brev. Den som
måste bluffa tar minsta klivet, för det är billigast. Den som säger sanningen
hoppar till sina tärningar, för det är sant. Ett kliv blir därför ett tecken på
bluff och ett stort hopp ett tecken på sanning, och bordet kan bedöma handen på
storleken.

En bluff är tvingad: den som inte kan säga sanningen måste ändå höja. Hur den
läggs är ett val, och valet står i taktikfilen som `bluffkliv`:

- **`minsta`** — bluffen är den minsta lagliga höjningen. Den billigaste lögnen,
  för ett lägre falskt påstående synas mer sällan. Priset är att klivet avslöjar
  den.
- **`tärning`** — bluffen dras ur `OUTCOME_P`, villkorad på de lagliga
  påståendena. Det är precis den fördelning en ärlig höjning har, så de två går
  inte att skilja på storleken, vid vilken oförutsägbarhet som helst. Priset är
  att ett högre falskt påstående synas oftare, så bluffen kostar fler liv.

Den ärliga säger alltid vad tärningarna visar. Den behöver inte dölja något, för
det är bluffen som ska se ut som den.

Samma flagga styr slaget utan titt. Den som skakar och inte tittar lägger sitt
påstående på samma sätt, så att ett slag utan titt inte går att skilja från ett
med. Tidigare drog den vägen likformigt över alla steg medan den sedda bluffen
drog ur tärningarnas fördelning, alltså två olika svansar för samma spelare.

Meier är inget undantag. Med `tärning` kan en bluff landa på Meier lika väl som
på något annat tärningslikt påstående, och den som har Meier säger det. Ett
undantag för Meier vore en tröskel som flaggan inte kan uttrycka.

Öppningen ligger utanför regeln. Den har inget kliv att utgå från, och den som
öppnar kan alltid säga sanningen, så där finns ingen tvingad bluff. Öppningens
bluffrekvens styrs av `bluff_oppning`.

### Klivet når den som svarar

Att dölja klivet vore verkningslöst om ingen kunde bedöma det. Klivet är offentligt:
bordet ser både påståendet och vad som stod innan. Motorn räknar därför ut
`kliv = rank(förra) - rank(claim)` och skickar det till den som ska svara, vid
sidan av påståendet, livläget och vem som bär påståendet. Vid en öppning är
klivet `None`, för där finns inget att bedöma.

Spelaren väger klivet enligt fyra tal i taktiken:

```
q = statistik * tärningarna + (1 - statistik) * motståndarbild
q = klivvikt * klivkurva(kliv) + (1 - klivvikt) * q
```

`klivkurva` har tre klasser: ett kliv, två till tre, och fyra eller fler.
`klivvikt` 0 betyder att klivet inte används, och det är standardvärdet: tills
talen sätts spelar bordet som förut. Kurvan är samma linjära blandning som
`statistics_trust` redan gör mellan tärningar och bedömning, och av samma skäl:
den går att räkna på för hand och den kan inte ge ett värde utanför 0–1.

Ett kliv säger något om hur påståendet restes, inte om hur starkt det är. Därför
ska `klivvikt` vara klart under 1. Vid 1 lyssnar spelaren bara på klivet och
glömmer tärningarna, och då synar hen ett kliv på 31 lika gärna som ett kliv på
66.

### Beslut 3 — Syna eller skicka (ser dem inte)

Här vet agenten inte vad tärningarna visar. Den kan bara använda:

- påståendet `B` som signal,
- sin tro på hur ofta `B` är en bluff,
- ställningen (egna liv, antal spelare kvar).

Detta är den svagaste punkten för en agent som inte använder en bild av
motståndaren, och det är därför `q`-modellen (avsnitt 5) behövs.

Policy:

```
syna om   P(bluff | B) · L_win(B)  >  (1 − P(bluff | B)) · L_lose(B)
```

Det vill säga: syna när spelvärdet är positivt. Med den fasta
tron `P(bluff | B) = q` blir villkoret exakt `q > q*(B)` (tabellen i 3.1).
`caution` höjer tröskeln (synar mer sällan); `opponent_profiling` ersätter `q` med den
motståndarspecifika uppskattningen (avsnitt 6).

### Beslut 4 — Bägaren tillbaka efter ett helt varv

Bägaren har gått ett helt varv och är tillbaka hos den som satte påståendet. Den
får **inte skicka vidare**. Den måste syna eller höja, och vid Meier är höjningen
ett omslag som börjar en ny omgång.

Först väljer agenten mellan att syna och att höja. Väljer den att höja slås
tärningarna om, och då väljer den att titta eller att påstå utan att titta.

**Valet att syna.** Det som skiljer det här beslutet från alla andra är att
agenten vet något om sitt eget påstående. Har den tittat vet den om det var sant;
har den påstått utan att titta vet den inte. Den kunskapen bor i taktikfilen och
inte i formeln. Formeln räknar med tärningarnas bild som vanligt; reglerna prövas
först:

```yaml
taktikregler:
  - om: jag sade påståendet och påståendet är falskt
    gör: syna
  - om: jag sade påståendet och påståendet är sant
    gör: slå
```

Att syna sitt eget falska påstående kostar ingenting: efter ett helt varv är det
den som skickade vidare sist som betalar. Det är därför en karaktär och inte en
kalkyl, och en spelare som hellre bär sitt eget påstående skriver `gör: slå` på
den falska raden. Den andra raden behövs för att formeln annars synar ett
påstående som spelaren vet håller.

Lade agenten påståendet utan att titta finns ingen kunskap, och då gäller formeln
från beslut 3 med `q = p_win(B)` ur tabellen.

Kunskapen är privat. Bara den som satte påståendet får den, och bara här. Ingen
annan del av bordet får veta vad bägaren visade förrän någon synar.

**Valet att höja.** Jämför de två vägarna och välj den med högst `V`.

- Titta är bättre när de nya tärningarna är starka (du kan påstå nära
  sanningen och slippa risken).
- Att inte titta är bättre när du ändå måste höja högt och tärningarna sannolikt är
  svaga — då slipper du bluffa med vetskap, och motståndaren får ingen
  bedömningsvinst från din tvekan.

Beslutet fattas utan att titta (agenten väljer först, ser sedan). Det är
regelmässigt korrekt: valet är gjort innan locket lyfts.

---

## 5. q-modellen: BASE:s fasta tro

BASE använder ingen bild av motståndarna: hennes tro är bordets nivå, inte den
enskilda motståndarens. Men en
agent som överväger att syna måste anta något om sannolikheten att påståendet är
en bluff. Två ytterligheter är oanvändbara:

- Anta alltid en ärlig motståndare → syn förlorar alltid → BASE synar aldrig →
  matcher tar aldrig slut via syn.
- Anta slumpade tärningar → BASE synar allt över 62 → naivt mot en bluffare.

Nyckeln är att sannolikheten att en syn vinner inte är en enda siffra — den
beror starkt på påståendenivån. Det följer direkt ur tärningarna: synaren vinner
om utfallet är *lägre* än påståendet, så

```
P(synaren vinner | B) = P(shown < B)
```

Kolumnen `P(shown ≥ B)` i tabellen i avsnitt 3 är komplementet. Där syns
formen: på 31 vinner synaren alltid, på 66 ungefär fyra gånger av fem, och på
Meier nästan aldrig — bara om tärningarna också visar Meier, och då förlorar
synaren två liv.

I en spelad serie är fördelningen ojämn: agenterna synar sällan på låga
påståenden, de skickar vidare eller slår över i stället. De nivåer som faktiskt
synas är därför få, och en mätning på dem säger mer om *vem som valde att syna*
än om tärningarna. Tabellen härleds därför ur `FACE_WEIGHTS`, inte ur en serie.

Tron behöver därför en form per nivå: en syn på 64 är något annat än en syn på
31. Men formen får inte mätas i förväg. En mätning på våra egna agenter säger
mer om vem som valde att syna än om tärningarna, och den fryser fast ett
beteende som sedan ändras.

Därför är tron tärningarna från början, och lär sig formen vid bordet:

- Utgångsvärdet är hur ofta tärningarna inte når upp till påståendet
  (`CALL_ODDS[claim].p_win`). Det är ett faktum om reglerna, inte om beteende:
  31 håller alltid, 65 håller i 27 fall av 100.
- Bordets facit per nivå flyttar tron. `level_bluff_rate(B)` blandar
  tärningarna med `revealed_by_level` och `bluffs_by_level`, med bedömarens
  vikter per sort, och `PRIOR_STRENGTH` (fyra) avslöjanden som motvikt.
- Undantaget är omgångens första påstående. Reglerna låter den som öppnar påstå
  det sanna, ett högre eller ett lägre värde, så nivån säger ingenting om
  påståendet är sant. `belief` svarar då talet `bluff_oppning` — bastaktiken har
  det på noll och tror alltså på öppningen, så svaret blir att skicka vidare.
  Statistiken flyttar inte den bilden, för den räknas per nivå och inte per
  situation.
- Det som inte går att räkna fram är hur motståndaren väljer nivå — om hen höjer
  ett steg eller flera, säger mindre än hen vet, eller bluffar frivilligt. Det
  lärs bara av beteende, och därför flyttar bordets facit bilden. Se
  [bluffbilden](bluffbilden.md).
- `START_BLUFF_LEVEL = 0,4` finns kvar som förhandstro för **bordets samlade**
  bluff-frekvens, där en frekvens över hela bordet mäts. Den är inte spelarens
  bild av ett påstående.

Att höga påståenden ändå syns oftare kommer ur tärningarna, i `CALL_ODDS`.
`p_win` är sannolikheten att en syn vinner mot ett påstående på den nivån, och
den är ett faktum om reglerna. Tron säger hur ofta påståendet är bluff. Oddset
säger vad synen är värd.

### 5.1 Varför ingenting mäts i förväg

Den tidigare modellen hade en fryst tabell, `CALL_PRIOR`, byggd av en mätning på
spelade serier. Den hade två fel. Mätningen sa mer om vilka nivåer som synades
än om tärningarna, och tabellen låste fast ett beteende som sedan ändrades utan
att tabellen följde med.

En tabell som är mätt kan dessutom smyga in ett antagande som ser ut som
aritmetik. Ett exempel: att en bluff alltid ligger ett steg över handen. Det
antagandet ger en snygg kurva, men kurvan kommer ur antagandet och inte ur
tärningarna.

Nu finns tre tal, alla ansatta och alla redovisade som val:

| tal | värde | vad det är |
|---|---:|---|
| `START_BLUFF_LEVEL` | 0,40 | hur ofta ett påstående är bluff, innan bordet vet något |
| `START_CALL_RATE` | 0,25 | hur ofta en spelare synar, innan bordet vet något |
| `START_VARIETY` | 0,75 | hur jämnt en spelare fördelar sina svar |

De prövas beteendemässigt, inte mot en mätning. Ändras spelet när de ändras är
det en upptäckt, inte ett fel.

### 5.2 Meier — ett dyrt påstående, inte ett påtvingat

Ett Meier-påstående har en egenhet i spelets mekanik: om ingen synar går bägaren ett
helt varv, och den som påstår får då välja mellan att syna och att slå om och
börja en ny omgång. Väljer den att slå om kan en omgång ta slut utan att någon
förlorat ett liv.

BASE har ingen regel som tvingar fram en syn på Meier. Valet är ett vanligt
EV-val bland de tre lagliga svaren. Att Meier ändå syns i praktiken beror på
priset: att bära påståendet är dyrt, eftersom tärningarna oftast visar lägre och
den som bär det då förlorar två liv. Spelvärdet av att bära Meier ligger kring −0,92.
Att skicka vidare är alltså inte förbjudet — det är bara sämre.

Det är skillnaden mellan en regel och en konsekvens, och den är
avgörande för maskinen: en regel tar bort ett lagligt val, en konsekvens låter
värderingen styra. Samma sak gäller de andra två svaren.

Terminering. Utan tvångsregel måste termineringen vila på något annat.
Den gör det: påståendet är monotont stigande inom en omgång, och varje höjning närmar
sig Meier. När Meier väl står på bordet är en syn så pass mycket bättre än att
lägga sig att den blir vald. I spelade serier har alla livsförluster kommit ur
en syn — ingen omgång har tagit slut på annat sätt. Motorn har
dessutom ett skyddsnät som tvingar fram en syn om en omgång drar ut på tiden.

### 5.3 En ärlig konsekvens av designen

Med den påståendespecifika tabellen synar BASE selektivt: låga påståenden (≤ 54) skickas
vidare, höga påståenden (61–66) synas när EV går jämnt upp, och Meier syns eftersom
priset att bära det är så högt. Detta är starkare än både "syna allt" och "syna
aldrig", och BASE vinner ca 32 % mot de fyra preseterna (baslinje 25 %, fyra
spelare). En agent som väger in bilden (högre `opponent_profiling`) kan slå BASE genom att skjuta tron
rätt per motståndare.

BASE svarar alltså på ett påstående med tre lagliga val — syna, skicka vidare eller
slå — och värderar dem på samma skala (mitt spelvärde). Vilket som
vinner beror på påståendet: låga påståenden inbjuder till att slå, mellanpåståenden till
att skicka vidare, höga påståenden till att syna. Det är spelets egen textur, inte en
pålagd regel.

### 5.4 Platsen i varvet

Ett pass är inte samma sak var i varvet man sitter. Den som sitter sist före den som satte
påståendet lämnar bägaren till en spelare som vet om påståendet håller, och som
därför synar ett falskt påstående och höjer över ett sant. Passet är då ett vad,
inte en gratis väg ut. Tidigare prisades alla pass med bordets synchans, som om
varje pass gick till en okänd spelare.

Två uppgifter räcker, och båda syns vid bordet:

| Uppgift | Vad den säger |
|---|---|
| `svar kvar i varvet` | antal spelare mellan mig och den som satte påståendet, den senare inräknad. 1 = jag sitter sist |
| `den som satte påståendet tittade` | om bägaren lyftes när påståendet lades |

Att titta är att lyfta på bägaren, så det syns — se `docs/bluffbilden.md`, där
bordets vy av ett påstående utan titt står i klartext. Uppgiften är alltså
offentlig och hör hemma i underlaget, till skillnad från motståndarens tärningar.

`_p_testad` delar därför passets värde i två grenar: chansen att påståendet
testas om det är falskt, och om det är sant. Med `svar_kvar = 1` och en motspelare
som tittat blir den första 1 och den andra 0. Utan uppgift om platsen faller båda
tillbaka på bordets synchans, alltså dagens värdering.

Höjningen som `slå` värderas mot räknas fortfarande med bordets medelvärde. Den
som slår blir själv den som sätter påståendet, och den platsen — hur många som kan
svara efter mig — är inte inkopplad än.

Hur mycket av platsen spelaren tar in är profilens `förutseende`. Noll betyder
att spelaren inte tänker på vem som får bägaren och värderar passet som bordets
medelvärde; ett betyder att den ser platsen fullt ut. Talet finns för att två
spelare i samma ställning ska kunna svara olika utan att någon av dem räknar fel:
den ene hör varningen, den andre hör den inte.

Alla taktikfiler står på 0 i dag. Formeln räknar alltså ingen plats just nu, och
passet värderas som före 2026-11-28. Platsen finns kvar i underlaget, så en
taktikregel kan fortfarande använda den, och en taktik som sätter talet över 0
slår på räkningen igen.

---

## 6. Motståndarprofil (bilden av motståndaren)

`opponent_profiling` avgör hur mycket agenten låter en motståndarprofil styra sina
beslut. Bilden **byggs åt alla**, även åt en spelare med vikten 0: att göra en
bedömning och att använda den är två skilda saker. Vikten 0 stänger dörren —
`opponent_profile` lämnar aldrig ut bilden — men bedömningen står kvar i bordets
minne och i loggen, så analysen får en bedömare per spelare i stället för bara
de läsande.

Arbetet är delat i två roller med skarp gräns:

- Sekreteraren (`OpponentTracker`) bokför vad som hänt vid bordet: antal påståenden,
  hur många som avslöjats genom en syn, hur många av dem som var bluffar, hur
  spelaren svarat. Rena siffror, ingen tolkning.

Påståendena räknas i fyra sorter, enligt `CLAIM_KINDS`: efter egen titt
(`looked`), efter eget slag utan titt (`unlooked`), skickat vidare utan titt
(`sent_on`) och efter ett fullt varv när höjning krävs (`full_lap`). Att skicka
vidare är också ett påstående: spelaren tar över ansvaret för det utan att ha
tittat, och det är den som bär påståendet som förlorar livet när det fälls.
Sekreteraren lägger ingen vikt vid någon sort; vikten hör till bedömaren.

Facit räknas på samma sätt per sort: `revealed_<sort>` och `bluffs_<sort>`.
Attribueringen följer påståendet, inte annonseringen, så den som skickat vidare
får facit för det den bar.

Facit bokförs också per påståendenivå, i `revealed_by_level` och
`bluffs_by_level`. Det är ur den räkningen formen över nivåerna kan läras vid
bordet. Ingen tabell behöver då mätas i förväg.
- Bedömaren (`OpponentReader`) tolkar siffrorna och sätter profilen. Här är
  LLM:en den som dömer — den avgör helt själv vad beteendet betyder
  ("bluffbenägen", "försiktig", "oförutsägbar").

Motståndarprofilen innehåller:

- `call_rate` – hur ofta motståndaren synar, i andel av sina svar,
- `bluff_rate` – hur ofta motståndaren bluffar, i andel av avslöjade påståenden,
- `bluff_by_band` – samma frekvens per påståendeband, för de band hon har facit i,
- `predictability` – hur förutsägbar motståndaren är,
- `kind` – en kort etikett,
- `call_confidence` – hur mycket av synbilden som är hennes egna svar,
- `bluff_confidence` – hur mycket av bluffbilden som är hennes egna facit.

Talen är **absoluta**: sju av tio betyder sju av tio, inte "som bordet". Ett tal
som saknas är `None`, inte en nolla och inte ett mittenvärde. I loggen skrivs
okända tal inte alls.

Agenten får aldrig veta motståndarens verkliga parametrar — bara gissa ur
offentligt beteende. Det är inte bara en konvention: sammanställningen byggs av
`OpponentTracker`, som per konstruktion bara tar emot offentliga händelser.

Utan LLM faller bedömaren tillbaka på sekreterarens aritmetik, så en serie utan
LLM kan spelas klart utan nätverk. Är LLM:en vald gäller den: ett anrop som inte
går igenom avbryter matchen i stället för att formeln tar över.

Vikterna ligger i `meier/reading.py`, inte i räkningen, eftersom de är en
tolkning och inte ett faktum:

| sort | vikt |
|---|---:|
| efter titt | 1,0 |
| utan titt | 0,5 |
| skickat vidare | 0,5 |
| fullt varv | 0,0 |

Båda spåren använder samma tabell, den aritmetiska profilen och siffrorna
modellen får. Annars dömde de samma historik olika.

### 6.02 Bilden görs när matchen är slut

Spelarna bedömer varandra **en gång per match**, när matchen är slut, och
spelar matchen på den bild de hade med sig in. Det är en medveten avgränsning:
en människa kan inte bedöma en motståndare efter ett påstående, och knappt
efter en omgång. Man får lära känna sina motståndare över längre tid.

Följderna:

- Under match 1 har ingen bedömare någon bild. Besluten vilar då på bordets egna
  tal (`level_bluff_rate`), precis som för en spelare som inte bedömer.
- När matchen tar slut räknas bilden fram (`Session._assess_opponents` →
  `OpponentReader.assess`) och sparas på bordet, per bedömare.
- Nästa match börjar med den bilden, om serien spelas med minne. Utan minne
  börjar varje match utan bild.
- Har underlaget inte ändrats sedan förra bedömningen står bilden kvar, utan
  ett nytt modellanrop: en motståndare som slogs ut tidigt får ingen ny bild
  bara för att matchen spelades vidare.
- Profilens `minne` avgör hur långt bakåt bilden läses: ett tal ger de senaste
  avslöjandena, utelämnad nyckel ger hela serien. Minnet är en förmåga och hör
  till profilen, inte till taktiken. Bedömaren läser då genom en vy av bordet
  (`OpponentTracker.windowed`) som bara bär de senaste facit; bordets egen
  räkning rörs inte, och bilden skrivs alltid på det riktiga bordet. Se
  `docs/styrfiler.md`, avsnitt 7.

Det gör också att en match kostar som mest ett bedömningsanrop per motståndare, i
stället för ett per nytt bevis. Rutan "Motståndarbilder" i webbappen visar
därför bilden från förra matchslutet, och slutbedömningen visar den nya.

### 6.03 Konfidensen räknas per fält och ur spelarens egna iakttagelser

Agenterna får dra snabba slutsatser om varandra — det är meningen. Men de
gissar, och en gissning byggd på en enda syn är inte värd lika mycket som en
byggd på tjugo. Därför sätter underlaget ett tak på hur säker bilden får bli,
och taket räknas **per fält och per spelare**:

```
underlag_syn   = antal svar hon själv gett
underlag_facit = vägt antal avslöjade påståenden om henne (fullt varv väger 0)
vikt(n)        = n / (n + 6)                       # POOL_STRENGTH
call_confidence  = min(LLM:ens egen konfidens, vikt(underlag_syn))
bluff_confidence = min(LLM:ens egen konfidens, vikt(underlag_facit))
```

Två saker skiljer detta från hur det var förut:

- **Per spelare.** Förut räknades taket på bordets alla synar. Då fick en spelare
  med två facit samma konfidens som en med sextio, så länge bordet synat mycket.
  Nu är det hennes egna iakttagelser som räknas; bordets total säger hur mycket
  *bordet* vet, inte hur mycket vi vet om *henne*. `evidence_strength()` finns
  kvar och beskriver bordet, men sätter inget tak längre.
- **Per fält.** Synbilden vilar på hennes svar och bluffbilden på hennes facit.
  De är olika många, och en mogen synbild ska inte ärva svagheten i en tunn
  bluffbild. Förutsägbarheten läses ur svaren och använder därför
  `call_confidence`.

Samma vikt styr poolingen i 6.06. Att "hur mycket jag vet om henne" och "hur
mycket hennes eget tal får flytta tron" är samma tal är avsiktligt: de kan inte
glida isär.

Båda underlagen skickas med i sammanställningen till modellen, så den vet hur
tunt det är när den dömer.

### 6.04 Fyra egenskaper gissas, en i taget

Profilen bär inte bara tal över vad motståndaren gjort. Den bär också
bedömarens **gissning** om hennes fyra egenskaper — samma fyra som varje
spelare själv har: försiktighet, statistiktilltro, oförutsägbarhet och
motståndarprofilering. Det är en tro, inte en mätning, och den tas fram en
egenskap i taget, som en människa läser av en motståndare vid bordet.

| Egenskap | Det spelaren ser | Gissningen |
|---|---|---|
| Försiktighet | hur ofta hon synar jämfört med bordet | `1/(1+kvoten)`: synar hon som bordet blir det 0,5 |
| Statistiktilltro | hur ofta hon synar de **starka** påståendena | `synfrekvens/tärningarnas`, där tärningarna säger 82 % |
| Oförutsägbarhet | om hon gör samma sak i samma läge | variationen i hennes svar |
| Motståndarprofilering | om hon behandlar olika spelare olika | spridningen i synfrekvens mellan dem hon mött ofta |

Statistiktilltro syns bara i de starka påståendena. Tärningarna säger att ett
starkt påstående är falskt i 82 fall av 100, så den som följer tärningarna synar
dem nästan varje gång. Den som går på bordet har sett att den som höjer oftast
har täckning och lägger sig. De svaga påståendena synar nästan ingen, så de säger
inget om tilltron.

Riktningen har vänts två gånger. Först mätte gissningen hur mycket *mer* hon
synade de starka påståendena, med ett golv vid 0 som gav varje normal spelare
exakt 0,0. Sedan vändes statistiktilltron själv (2026-11-26), och gissningen
vändes med: den mäter nu hur nära tärningarnas synfrekvens hon ligger. Trögheten
gör att även en som följer tärningarna synar mindre än tärningarna säger, så
gissningen hamnar under 1 för henne. Hur mycket är inte mätt.

Tre saker gäller för alla fyra:

- **En egenskap i taget.** Varje gissning bygger bara på det som hör till den
  egenskapen. Att hon synar mycket säger något om försiktigheten och inget om
  profileringen.
- **Tomt är tomt.** Räcker inte underlaget lämnas egenskapen ogissad i stället
  för att fyllas med 0,5. Ett mittental skulle läsas som "medel", och det är en
  åsikt ingen har.
- **Ord, inte bara tal.** Gissningarna skrivs ut som en mening till agenten
  ("Hon väger risk mot vinst, räknar hårt på tärningarna …") och sparas i
  loggen som `guessed`. Det är den meningen en människa hade sagt till sin
  granne, inte procentsatserna.

Med en LLM gör modellen gissningarna själv och får då underlaget för varje
egenskap: vad hon svarade på, band för band, och vem hon mötte, motståndare för
motståndare. Utan LLM räknas samma fyra ur samma siffror, så en serie utan
nätverk får en bild den också.

Gissningarna är ett omdöme, inte ett mått. De används där ett omdöme hör hemma:
i orden agenten får läsa om motståndaren, och i analysen av vad spelarna trodde
om varandra. Sannolikheterna i draget räknas fortfarande ur de uppmätta
frekvenserna (6.06–6.07), så ett omdöme kan aldrig flytta en tröskel.

### 6.05 Klartext för människan

Profilen är tekniska tal. För att en människa ska kunna se vad agenten *tror*
översätter `OpponentProfile.describe()` dem till en mening, med siffrorna kvar i
parentes:

> Försiktig: bluffar nästan aldrig (bluff 10 %, gott underlag), synar sällan
> (syn 20 %, gott underlag) och är mycket förutsägbar (förutsägbarhet 90 %,
> gott underlag).

Underlaget står per fält, eftersom konfidensen räknas per fält (6.03). En bild
kan vara mogen om hennes synande och tunn om hennes bluffande, och texten ska
säga det i stället för att jämna ut dem.

Översättningen är ren presentation — den påverkar aldrig ett beslut. Samma idé
används för spelarens egen kända karaktär i spelarlistan (`describe_params`), så
att en profil med hög försiktighet blir "Försiktig, håller sig till
tärningarna och varierar sig sällan; bedömer motståndarna lite (försiktighet
80 %, statistik 50 %, oförutsägbarhet 20 %, bedömning 50 %)".

I webbappen syns motståndarbilderna i spelfliken under Motståndarbilder. Rutan
visar bilden från förra matchslutet och rör sig inte under matchen; den nya
bilden syns i slutbedömningen när matchen är klar.

### 6.0 Hur profilen får användas: relativt, aldrig absolut

Detta är den subtilaste punkten i hela modellen. Bilden bär en **absolut**
frekvens, men beslutet får inte använda den rakt av. Skälet:

- `nivå(41)` är låg. Nästan ingen bluffar till ett lågt påstående.
- En motståndare som bluffar dubbelt så ofta som bordet har frekvens 0,8 — men
  det säger inget om påståendenivån. Sätter man in 0,8 som `P(vinst | 41)` synar
  agenten påståenden som nästan alltid är sanna, och förlorar.

Därför räknas kvoten mot bordets nivå, och den kvoten skalas in i tron:

```
band   = påståendets band (se nedan)
bordet = bordets bluff-frekvens i bandet            # band_bluff_rate
hennes = (hennes bluffar + 6 · bordet) / (hennes facit + 6)   # partiell pooling
kvot   = hennes / bordet
signal = 1 + reading · (kvot − 1)                  # agentens egen ovilja
P(vinst | B, spelare) = nivå(B) · signal
```

- `reading = 0` ger exakt `nivå(B)` (ingen bedömning, oavsett motståndare).
- `reading = 1` ger motståndarens frekvens fullt ut, uttryckt som en kvot.
- Har hon inga facit i bandet används hennes tal över **alla** nivåer i stället,
  dämpat av `bluff_confidence`: en benägenhet flyttar med mellan nivåer, men ett
  tal som vilar på andra nivåer väger lättare. Utan underlag alls blir kvoten 1,0
  och då gäller bordet.
- Kvoten klipps till 0,25–4,0, och resultatet till 0,95, så ett litet urval inte
  kan slå över.

**Varför band och inte enskilda nivåer.** Meier har 21 påståenden, och en spelare
får några tiotal facit per serie. Ett enskilt påstående får då ett eller två
facit — för tunt för ett eget tal. Nivåerna delas därför i fyra band efter
**rang**, inte efter siffrorna: 21 är högst och 31 lägst, så 21 hör till det
högsta bandet och 31 till det lägsta. Ett band får tillräckligt många facit för
att bära ett tal, och nivåerna i ett band möts under likartade förhållanden.

**Varför pooling och inte en rå kvot.** En spelare med två bluffar av tre facit
har frekvens 0,67 — men det är tre slantsinglingar, inte ett mönster. Poolingen
drar hennes tal mot bordets med vikten `n / (n + 6)`: vid tre facit väger hennes
eget tal 0,33, vid trettio väger det 0,83. Det ersätter den handpålagda
dämpningen med profilens konfidens, som förut gjorde samma sak med ett fast tal.
Dämpas ett bandtal en gång till skulle urvalet räknas två gånger, så det görs
inte.

Bordets bandtal är i sin tur poolat mot tärningarna, precis som
`level_bluff_rate` är det per nivå: innan bordet avslöjat något i bandet gäller
hur ofta tärningarna inte når upp till påståendena där.

### 6.07 Synbenägenheten styr hur mycket agenten bluffar

Samma konstruktion används för `call_rate`, men mot en annan referens:
bordets synfrekvens (`table_call_rate()`, bordets egna svar). `bluff_rate` säger
hur ofta motståndaren bluffar; `call_rate` säger hur ofta hon synar. En
motståndare som gärna synar gör varje bluff dyrare, så agenten ska bluffa mindre
mot henne.

```
kvot   = profil.call_rate / bordets_synfrekvens      # 0,5 / 0,25 → 2,0
faktor = 1 + profil.call_confidence · (kvot − 1)
P(syn | påstående) = min(1, synfrekvens · faktor)
```

`call_factor` räknas fortfarande ut, men den styr inte längre påståendet. Den
vägen gick via den frivilliga bluffen: ett högre `opponent_factor` gjorde bluffen
mindre lönsam, och agenten lade sig närmare sanningen. Sedan bluffen togs bort
finns inget att skala, och grundtaktiken säger vad tärningarna visar oavsett hur
ofta motståndaren synar.

Bedömningen lever kvar i en annan väg. `bluff_rate` justerar tron på att ett
visst påstående är sant (`_opponent_prior`), och den tron går in i
`decide_response` som `opponent_q`. Möter agenten en känd bluffare stiger tron,
och då flyttas gränsen nedåt: nivåer som annars skickas vidare blir värda att syna.
Justeringen görs med **bandtalet** ur profilen när sådant finns (6.06), alltså
med hennes frekvens i det band påståendet ligger i.

Skalan måste vara relativ, inte absolut. Sätter man in en rå synfrekvens rakt på
0–1-skalan (där 0,5 är neutral) ser *varje* motståndare extremt försiktig ut.
Därför finns `START_CALL_RATE = 0,25` och `OpponentTracker.call_ratio()`: ratio
1,0 betyder "synar som bordet".

### 6.1 Den läckagefria regeln (obligatorisk)

Profilen får aldrig använda information som inte var offentlig vid
beslutstillfället. I synnerhet:

- Bluffar kan bara räknas ur avslutade omgångar, där en syn avslöjade
  tärningarna. Den pågående omgången får aldrig bidra.
- Motståndarens dolda tärningar och framtida drag får aldrig ingå.
- Ett påstående utan att titta avslöjas av en syn som alla andra, och är det
  osant är det en bluff. Det räknas som `unlooked` och vägs halvt
  (`REVEAL_WEIGHTS`), eftersom spelaren inte visste vad tärningarna visade.

Anledningen är subtil men avgörande: `session.py` loggar `shown` (de faktiska
tärningarna) för varje påstående. Bygger man profilen ur hela loggen läcker framtiden
in i nuet — agenten "vet" då att ett påstående *var* en bluff, fast ingen kunde veta
det än. Det gör resultaten ogiltiga.

Modulen är byggd så att regeln inte kan brytas av misstag:
`OpponentTracker` tar emot enbart offentliga observationer via
`observe_bid`/`observe_decision`, och de faktiska tärningarna kommer in bara
via `reveal`, som motorn anropar *efter* att en syn avgjorts. Bedömaren matas
därför bara med `tracker.evidence(...)` — aldrig med sessionens logg.

### 6.2 Invariant att testa

Vi kör om en match med motståndarnas dolda tärningar ändrade och verifierar att
agentens beslut vid varje beslutspunkt är identiska. Ändras de, läcker
information in. Testet är en del av fas 1.

---

## 7. BASE — den starka referensen utan motståndarbild

BASE är en stark, fryst, motståndaroberoende referens. Den:

- maximerar förväntad överlevnad/slutplacering (avsnitt 2), inte poäng per steg,
- har bordets nivåtro (avsnitt 5) och använder ingen bild av enskilda motståndare,
- deltar i matcherna och är samtidigt jämförelsenivå för AI-agenterna.

Att BASE deltar (inte bara räknar offline) ger interaktionseffekter: vi kan se om
en profil vinner för att den är bra, eller för att den stör BASE specifikt.

Skillnaden mellan en bedömande profil och BASE är exakt värdet av bedömning.

BASE:s egna parametrar är `caution = 0,5, statistics = 0,5,
unpredictability = 0,2, reading = 0,0`. Att `unpredictability` inte är noll gör
att BASE också varierar sitt spel — en referens som spelar exakt samma drag varje
gång vore för lätt att genomskåda.

### 7.1 Kalibrering: härled, validera

BASE:s *sannolikhetsmodell* härleds analytiskt ur `FACE_WEIGHTS` (avsnitt 3) — den
är exakt och behöver ingen data. Ordningen är:

1. Härled den exakta sannolikhetsmodellen (görs i kod, en gång).
2. Sätt utgångsvärdena `START_BLUFF_LEVEL`, `START_CALL_RATE` och `START_VARIETY`
   (avsnitt 5.1). De är val, inte mätningar.
3. Låt bordet lära sig formen per nivå. Ingenting fryses, för ingenting är mätt.
4. Validera att BASE vinner över de fyra befintliga rollerna. Gör den inte det
   har vi hittat ett fel i härledningen — vilket är precis vad en kontrollgrupp
   ska avslöja.

Varför färsk data och inte de gamla loggarna: de spelades av LLM-spelare, som
bluffar mer än de strategiska agenterna. Kalibrerar man BASE mot dem blir den för synbenägen mot
strategiska motståndare och vinner sämre. Detta upptäcktes under fas 1 och är ett
konkret exempel på varför frysning + färsk kalibrering är ett krav.

---

## 8. Fallback och felvägar

- Ogiltigt påstående från modellen: motorn korrigerar (`_coerce_higher`,
  `_enforce_bid`). Policyn räknar alltid fram ett lagligt påstående, så inget olagligt
  påstående kan nå bordet.
- Ingen höjning finns (påståendet är Meier): `slå` är omöjligt. Policyn väljer
  `syna` eller `skicka` — och synar alltid (avsnitt 5.2).
- Saknad motståndardata: med för få observationer faller agenten
  tillbaka på bordets nivåtro. `opponent_profiling` skalar hur snabbt profilen får genomslag.
- Tom historik (första omgången): alla agenter spelar som BASE tills data finns.
- LLM otillgänglig: matchen **avbryts**. En LLM-spelare får tre försök per
  beslut. Ger modellen inget användbart svar, eller faller anropet, höjs
  `LLMError` och spelet stannar. Reservpolicyn anropas aldrig, för då skulle
  simuleringen mäta en räkneregel och kalla det modellens spel. Webb-API:t
  svarar 502 med orsaken.

### 8.1 Fall: livelock när ingen synade

Symptom: matcher med flera agenter tog aldrig slut och avbröts först av en hård
gräns. Orsak: med `q` strax under
syn-tröskeln synade ingen agent. påståendet nådde Meier, gick ett varv, och
den som påstår slog om och började en ny omgång — utan att någon förlorade liv.

Åtgärd: Meier-regeln (avsnitt 5.2). Den är inte en heuristik utan en direkt följd
av spelets mekanik, och den gör terminering till en garanterad egenskap. Testet
`test_matches_always_terminate` låser den.

### 8.2 Fall: bedömande agent blev för passiv

Symptom: en agent med hög `opponent_profiling` skickade vidare allt och synade aldrig.
Orsak: `effective_q` kollapsade nivåtron till ett enda tal. Mot en
motståndare som bedömdes "ärlig" (låg absolut frekvens) blev `P(vinst)` djupt
negativ för alla påstående — även höga, där en syn i själva verket går jämnt upp.

Åtgärd: relativ justering (avsnitt 6.0). Motståndarens benägenhet skalas in i
nivåtron i stället för att ersätta den. Testet `test_a_reading_agent_still_calls`
låser den.

### 8.3 Fall: kvarglömd absolut bedömning

Symptom: `cecilia` och `david` (hög `opponent_profiling` + synbenägen
motståndarbild) förlorade nästan alltid.
Orsak: samma absoluta bedömning som 8.2 gjorde att de synade låga påståenden, där
nivåns bluff-frekvens är låg och en syn nästan alltid förlorar.

Åtgärd: samma som 8.2 (relativ justering). Efter fixen ligger spelarna
balanserat i självspelning: se tabellen i avsnitt 9.

---

## 9. Spelarna i registret

Spelarna bor i `meier/agents/roster.py`. Namnen är neutrala med flit. En
värderande etikett som "Rackar-Rakel" säger åt modellen vem den *ska vara*, och
då spelar den en karikatyr i stället för att spela spelet — och det går inte att
veta om profilen vinner på sin taktik eller på sin etikett. Beteendet styrs av
explicita parametrar, aldrig av namnet.

| Namn | Roll | Förs. | Stat. | Oförut. | Bedömn. | LLM | Kort beskrivning |
|---|---|---:|---:|---:|---:|---|---|
| Axel | `axel` | 0,50 | 0,50 | 0,20 | 0,00 | nej | Grundtaktiken; referens utan LLM |
| Berit | `berit` | 0,50 | 0,50 | 0,20 | 0,00 | ja | Samma taktik som Axel, men med LLM |
| Cecilia | `cecilia` | 0,80 | 0,50 | 0,20 | 0,50 | ja | Försiktig; undviker risk |
| David | `david` | 0,50 | 0,20 | 0,20 | 0,80 | ja | Bordsläsare; bilden väger tyngst |
| Elsa | `elsa` | 0,50 | 0,50 | 0,80 | 0,50 | ja | Oförutsägbar; varierar sitt spel |
| Filip | `filip` | 0,502 | 0,479 | 0,318 | 0,42 | ja | Beräknande; egen taktik |
| Görel | `görel` | 0,4964 | 0,4842 | 0,3942 | 0,4028 | ja | Beräknande; Filips speltaktik med egna tal |
| Helge | `helge` | 0,35 | 0,40 | 0,10 | 0,05 | ja | Beräknande; talen är det uppmätta optimumet |
| Inga | `inga` | 0,35 | 0,40 | 0,10 | 0,05 | ja | Helges tal; taktiken `listig` döljer klivet |
| Johan | `johan` | 0,50 | 0,20 | 0,20 | 0,80 | ja | Davids tal och taktik; profilens `minne` 20 korta minnet |

Tabellen visar de fyra talen. Förmågorna står i samma block i filen och är
valfria: alla har `förutseende` 0,0, och alla minns hela serien utom Johan.

Axel är basmodellen (BASE): utan motståndarbild och utan LLM. Han är referensen — de
andra jämförs mot honom, och han får förlora ofta. Han är avsiktligt "good
enough", inte optimerad. Hans taktik innehåller ingen LLM; däremot
behöver hans enskilda drag inte vara reproducerbara ner på slumpnivå.

Berit spelar exakt samma taktik som Axel. Skillnaden är bara att hennes beslut
fattas av en LLM i stället för direkt av kärnan. Paret Axel/Berit mäter
alltså värdet av LLM:en och inget annat.

Cecilia, David och Elsa är samma kärna med **en** dimension olik baslinjen var,
och alla tre har en motståndarbild, Davids tyngst. Deras inbördes jämförelse
handlar därför bara om den dimension de skiljer sig i: försiktighet,
statistiktilltro eller oförutsägbarhet.

Inga har Helges tal och skiljer sig i en enda sak: taktiken `listig` lägger en
tvingad bluff där en ärlig höjning skulle ligga, i stället för på minsta klivet.
Paret Helge/Inga mäter därför vad det är värt att dölja klivet, med allt annat
lika. Det är samma grepp som Axel/Berit och Cecilia/David/Elsa, men för flaggan
i stället för för motorn eller en dimension.

Johan har samma tal och samma taktik som David, med ett enda tillägg:
profilens `minne: 20`. Minnet är en förmåga och inte ett sätt att spela, så det
står i profilen. Bilden av motståndarna byggs då på de senaste avslöjandena i
stället för hela serien. Paret David/Johan mäter vad det är värt att glömma, med
allt annat lika. Paret ligger hos David med flit: hans profilering är 0,8 och
statistiktilltron 0,2, så bilden väger tyngst hos honom och minnet har något att
göra.
Samma par på Helge (profilering 0,05) skulle mäta nästan ingenting.

Värdena är startpunkter. De kalibreras när vi utvärderar tillsammans.

### 9.1 Profil och speltaktik

En **profil** är spelarens parametrar tillsammans med en **speltaktik**. Profilen
gäller hela matchen och hela serien. Parametrar och speltaktik får ändras för en
spelare, men det är en **konfiguration**: den görs mellan serier, aldrig under en
match eller en pågående serie. Skälet är mätningen — en serie ska svara på hur
profilen spelar, inte på när den ändrades.

Undantaget är **slumpspelarna** (Slumpen 1–4, `meier/slump.py`). Deras profil är
inte konfigurerad: de fyra talen dras jämnt mellan 0 och 1, med två decimaler, och
en av taktikerna väljs med samma sannolikhet. En enskild match drar nytt varje
gång; en serie drar **en gång** innan första matchen och behåller värdena hela
serien. Det är samma regel som ovan, läst baklänges: inom en serie är profilen
fast, och därför går seriens siffror att läsa som en egenskap hos ett drag. En
serie vars profil ändå byttes mitt i syns i sammanställningen: `setup.stable`
blir falskt, och kvittot skriver ut vilka spelare det gällde.

Varje post i protokollet bär spelarens fyra tal och förmågorna
(`players[].params`; `minne` skrivs bara ut när det är kortat), taktikens namn
(`players[].taktik`), taktikens egna tal (`players[].taktik_tal`) och en flagga
för att profilen drogs (`players[].slump`). Taktikens tal loggas för att
en serie ska gå att läsa i efterhand: filen kan ha ändrats sedan matchen
spelades, och då säger namnet inget om hur räkningen var inställd. Kvittot (`meier/kvitto.py`) skriver ut samma sak som ren
text — en tabell med profilen och resultatet — så att en match eller en serie går
att spara utan att öppna loggen.

Speltaktiken är tre saker:

- **Formeln** — hur draget räknas fram. Den bor i koden. Dagens `BasePolicy` är
  bastaktiken `default`: den väger syna, skicka och slå mot varandra.
- **Talen** — elva tal som styr formeln, i `taktiker/<namn>.yaml`. Nio är
  andelar, två mäts i liv. Ändra ett tal och
  spelet ändras, utan kodändring. Ett uttrycksspråk i filen sköts upp: det finns
  bara en formel, och en parser för en formel kostar mer än den ger.
- **Flaggan** — `bluffkliv` väljer hur en tvingad bluffhöjning läggs, som
  minsta klivet eller dragen ur tärningarnas egen fördelning. Den är inte ett
  tal, för den väljer väg och mängden följer av valet.
- **Undantagen** — en platt lista i samma fil, för det formeln inte kan uttrycka
  ("ett liv kvar mot 11: syna"). Den första regeln som stämmer gäller.

Sex taktiker finns. De fem utöver bastaktiken är fem skolor, inte fem grader
av samma sak:

| Taktik | Spelare | Skolan |
|---|---|---|
| `default` | Axel | Väger syna, skicka och slå jämnt mot varandra |
| `tålmodig` | Berit | Bär hellre påståendet än betalar för att bli av med det, och synar aldrig Meier |
| `misstänksam` | Cecilia | Utgår från att en höjning är en bluff och synar tidigt |
| `oberäknelig` | David och Johan | Svår att läsa: påstår ibland utan att titta och värderar ojämnt |
| `kallhamrad` | Elsa | Räknar utan känslor; motståndarens liv väger som ett eget |
| `beräknande` | Filip, Görel och Helge | Tålmodig som tålmodig, men motståndarens liv väger mer och svajet är litet: få syner, och de ska fällas på underlaget |
| `listig` | Inga | Beräknande som `beräknande`, men en tvingad bluff läggs där en ärlig höjning skulle ligga: klivet avslöjar inte handen |

Taktikerna är parade med spelarna i rollordning, inte efter parametrar. Skälet är
mätningen: om varje taktik fick den spelare den passade bäst skulle taktik och
profil samvariera, och serien kunde inte säga vilken av dem som gjorde jobbet.

Vad spelaren tror om ett påstående — och varför det inte är en fast andel
bluffar — står i [bluffbilden](bluffbilden.md).

Profilen bor i `profiler/<nyckel>.yaml`: namn, beskrivning, de fyra talen,
förmågorna `förutseende` och `minne` och taktikvalet. Valet av LLM hör inte dit;
det görs per serie.

Formeln gäller båda beslutsmotorerna, men på olika sätt. För en regelspelare
räknar den fram draget. För en LLM-spelare är den en rekommendation, och hur
mycket modellen får se och följa är en serieinställning (9.3), inte en
takegenskap. Då går "samma speltaktik, två motorer" att jämföra. Paret
Axel/Berit delar parametrar men har olika taktik sedan de fyra skolorna delades
ut, så paret är inte längre en ren motorjämförelse. Vill man ha den tillbaka
sätter man Berit på `default` för en serie; det är en konfiguration mellan
serier.

En formel använder inte alla parametrar. `caution` betyder bara något inne i
`default`, och `statistics_trust` gör ingenting när `opponent_profiling` är noll: då blandas
utgångsvärdet med sig självt. Analysen grupperar därför per (formel, parametrar)
och slår aldrig ihop en parameter tvärs formler.

### 9.2 Spelrum för en LLM

Hur mycket en LLM-spelare får bestämma själv hör till **serien**, inte till
taktikfilen: samma taktik ska kunna köras med och utan frihet utan att filen
kopieras. Tre lägen är tänkta — `ingen` (bara de lagliga dragen, som i dag),
`visa` (dragen plus taktikens rekommendation) och `följ` (samma sak, med
instruktionen att följa rekommendationen). `följ` är ombedd, inte tvingad: tvingar
motorn fram draget följer modellen det per konstruktion, och då mäter läget
ingenting. Avvikelsen mäts i värde — skillnaden mellan valt och rekommenderat
drags spelvärde — inte i utfall, eftersom ingen vet vad som hade hänt annars.

Lägena är beslutade men inte byggda; `ingen` är dagens beteende.

### 9.3 Ingen seedning

Slumpen är en del av spelet och ska inte gå att spola tillbaka. Vi reproducerar
inte enskilda matcher; underlaget är serien och statistiken över tid. En taktik
som bara vinner med en viss slumpsvit vinner inte. Därför finns ingen seed att
sätta, varken i CLI:t eller i protokollet, och ingen ska lägga till en för att
"kunna köra om" en match. Testerna använder skriptade agenter i stället.

---

## 10. Gränssnitt mot agenten

Vid varje beslutspunkt får agenten:

- aktuellt speltillstånd (omgång, påstående, vem som bär påståendet, antal
  aktiva spelare),
- egna tärningar endast när de är kända (beslut 1 och 4-titta),
- senaste annonserade värde,
- antal aktiva spelare,
- tillgängliga drag (lagliga påståenden),
- begränsad, läckagefri historik om motståndarnas tidigare beteende.

Agenten returnerar ett strukturerat svar:

```json
{
  "action": "raise",
  "claimed_value": 51,
  "confidence": 0.7,
  "reason": "Motståndaren har ofta accepterat höga anspråk."
}
```

`confidence` loggas för analys men påverkar inte draget i fas 1 (draget ägs av
policyn). `reason` är LLM:ens fritext och sparas som `reasoning` i loggen.

---

## 11. Källor

- Borghetti m.fl.: opponent modeling och värdet av motståndarinformation i spel.
- Suspicion-Agent: strukturerade prompts för LLM-agenter i
  ofullständig-informationsspel.

*(Borghetti-referensen verifieras mot originalet innan den skrivs in i en
publicerad text; Suspicion-Agent = Guo et al., 2023.)*

---

## 12. Faser

| Fas | Innehåll | LLM behövs? |
|---|---|---|
| **1** | Exakt sannolikhetsmodell, BASE, parametrar + presets, läckagefri motståndarmodell | Nej |
| 2 | LLM-lager: profilen i ord, `reasoning`, A1–A4 i prompten; LLM:en väljer draget | Ja |
| 3 | Batchkörning + statistik per parameter (roterande start) | Nej |
| 4 | Web-UI för de nya profilerna | Nej |
| 5 | Kalibrering av presets och `q` mot färsk serie | Nej |
| 6 | Speltaktik som fil: mallar i kod, tal i fil, konfiguration mellan serier | Nej |
| senare | CFR / approximativ lösning som teoretisk baslinje | Nej |
