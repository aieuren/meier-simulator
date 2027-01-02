# Meier – LLM-baserade AI-spelare

En webapplikation och ett Python-bibliotek med oberoende, LLM-baserade
AI-agenter som spelar tärningsspelet Meier (också kallat Mia, Mire,
Kuriki och Kunito).

Fokus för första versionen: en agent som simulerar en spelare. Givet utfallet av
ett tärningsslag med två tärningar bestämmer agenten hur spelaren svarar – den
säger sanningen, ett högre eller ett lägre resultat. Fler agenter med olika
roller kan spela hela spel mot varandra.

> Vill du bara veta vad det här är? Läs
> [Om meier-simulatorn](docs/om-meier-simulatorn.md) – en kort genomgång för den
> som är nyfiken men inte ska bygga vidare. Den här filen är för dig som ska
> köra och ändra i koden.
>
> Vill du veta hur man spelar bra? Läs
> [Så spelar du Meier bra](docs/spela-meier.md) – det bästa upplägget vi hittat
> hittills, med vad mätningarna stödjer och var de inte räcker.
>
> Vill du veta hur en spelare fungerar? Läs
> [Spelaren](docs/spelaren.md) – profil och speltaktik i kompisspråk, ett tal i
> taget.
>
> Vill du veta vilka reglerna är? Läs
> [reglerna](docs/regler/meier-regler.md). [Granskningen](docs/regler/granskning.md)
> visar punkt för punkt att maskinen följer dem.

## Vad som finns

- Webbapp med tio flikar:
  - Om simulatorn – vad simulatorn är, del för del.
  - Profilen – värdena, och talen spelarna har i dag.
  - Speltaktiken – hur regelspelaren väljer bland de tre svaren.
  - Spelarna – spelarna i registret och valet av vilka som är med.
  - Enskild spelare – skriv in tärningsutfallet (två tärningar) och se spelarens svar.
  - En match – spelarna spelar mot varandra i ett fullt flöde fram till en syn.
  - Matchserie – kör många matcher och få statistik + ett JSONL-protokoll för
    analys. Fliken visar vilka som sitter vid bordet och kryssar för dem; samma
    val som i fliken Spelarna.
  - Matchanalys – välj bland matchloggarna och ställ frågor mot materialet.
  - Spelarsimulering – många serier i följd, med ny dragning av slumpspelarna
    i varje. Bara profilen och nyckeltalen sparas. Bordet kryssas för i fliken,
    med räknarspelaren och slumpspelarna förvalda.
  - Simuleringsanalys – välj bland simuleringskörningarna och ställ frågor mot
    dem. Båda analysflikarna svarar med en LLM och kan rita diagram (stapel,
    linje eller tabell). De har också ett frågeverktyg där du kör frågan själv,
    utan modell.
- Fjorton spelare – Axel, Berit, Cecilia, David, Elsa, Filip, Görel, Helge,
  Inga, Johan och Slumpen 1–4. Tretton av dem är LLM-agenter som fattar sina egna
  beslut inom spelets regler. Axel är referensen utan LLM. Slumpspelarna drar om
  sin profil för varje match.
- Interaktiv spelsession – spelarna möter varandra i ett fullt flöde
  fram till en syn. Slumpen avgör ordningen och vem som börjar. Varje steg
  bekräftas med Ett drag, eller så körs flödet vidare med Till syn
  eller Till slut på omgång. Varje svar sparas i en logg.
- Matchserie och statistik – spela N matcher mellan rollerna, se vinstfrekvens,
  bluffrekvens, höjningar och synar, och ladda ner hela protokollet som JSONL.
- Spelmotor – flera oberoende agenter spelar ett fullt Meier-spel mot varandra.
- Kommandoradsgränssnitt – kör agenten, en session eller ett helt spel.
- Regelmotor – fullständig poängordning, påståendejämförelse, syn-avgörande och
  slumpade tärningsslag.

## Regler (sammanfattning)

- Två tärningar läses som ett tal med den högsta tärningen först: 2 och 5 blir 52.
- 21 kallas Meier och är högst. Sedan faller ordningen ner till 31 (lägst).
- Spelaren skakar, tittar i smyg och påstår vad tärningarna visar: sant, högre eller lägre.
- Nästa spelare kan Syna (lyfta locket), Slå (säga ett högre påstående; den som
  slår får alltid titta på sina egna tärningar) eller Skicka vidare (samma påstående).
- Vid syn: visar tärningarna lägre än påståendet förlorar den som påstår ett liv. Visar de
  samma eller högre förlorar den som synade ett liv.
- Meier kostar dubbelt – om påståendet är Meier, eller om tärningarna visar Meier
  när någon synar, förlorar man två liv.
- När man mist tre liv är man ute. Sist kvar vinner.
- Kommer bägaren ett helt varv tillbaka till den som påstår måste denne höja.
  Tärningarna slås då om, och den som påstår får själv välja att titta på dem eller
  påstå utan att titta. Är påståendet Meier får spelaren i stället slå om och börja en ny omgång.

Poängordning (högst först):
21, 11, 22, 33, 44, 55, 66, 65, 64, 63, 62, 61, 54, 53, 52, 51, 43, 42, 41, 32, 31.

### Tärningens form

Tärningarna är avlånga, inte kubiska. Ändytorna (1 och 2) är kvadratiska,
långytorna (3–6) är längre. Längden är ungefär 1,3 gånger bredden
(`rules.DIE_ELONGATION`).

Vikten per sida följer sidans rymdvinkel från tärningens masscentrum
(`rules.FACE_WEIGHTS`). Det är den vanligaste modellen för en kropp som kastas
slumpmässigt: en yta längre bort från centrum täcker en mindre vinkel och blir
mindre sannolik. Med längden 1,3 mot bredden 1,0 blir en sida 3–6 därför 1,56
gånger så sannolik som en sida 1–2, inte 1,3. Se `docs/agent-model.md` §3.0.

Därför blir Meier (21) och 11 ovanligare än vid en kub, medan utfall som 65, 64
och 43 blir vanligare. Udda och jämn förblir ändå lika sannolika, eftersom 1 och
2 ligger på ändytorna (en udda, en jämn) och 3–6 på långytorna (två udda, två
jämna).

## Kom igång

Enklast: kör startskriptet. Det installerar beroenden om de saknas och startar
webbappen.

```bash
./run.sh                # startar i förgrunden (Ctrl-C stoppar)
./run.sh --background   # startar i bakgrunden, loggar till /tmp/meier_web.log
./run.sh --check        # kontrollerar bara att beroenden och port är redo
```

Öppna sedan `http://localhost:12000`.

Manuellt, om du hellre vill:

```bash
pip install -r requirements.txt
python -m uvicorn meier.web.app:app --host 0.0.0.0 --port 12000
```

> Efter en omstart av miljön: globalt installerade paket försvinner, och
> `python -m uvicorn` svarar då "No module named uvicorn". Kör `./run.sh` igen –
> skriptet upptäcker att paketen saknas och installerar om dem automatiskt.

### Kommandoradsgränssnitt

```bash
# Givet tärningsslaget 2 och 5: hur svarar spelaren?
python -m meier.cli announce 2 5 --role david

# Om spelaren slår efter ett tidigare påstående (måste höja)
python -m meier.cli announce 2 5 --role cecilia --previous-bid 43

# Spelaren möter en motståndares påstående
python -m meier.cli decide 43 --role berit

# Spela ett helt spel med flera oberoende agenter
python -m meier.cli play berit cecilia david

# Interaktiv session med steg-grind och logg
python -m meier.cli session

# Spela många matcher och skriv ett JSONL-protokoll för analys
python -m meier.cli match --count 20 --out matches.jsonl

# Sammanfatta ett tidigare protokoll
python -m meier.cli summarize matches.jsonl
```

### Roller

Spelarens egen profil bor i sex värden, inte i namnet. Fem mäts på skalan 0–1,
och minnet anges i antal. Namnen är korta; här är vad de står för:

| Parameter | Enkelt namn | Betydelse |
|---|---|---|
| `caution` | Försiktighet | Hur gärna spelaren undviker risk: det egna livet väger 0,5 + försiktigheten, så hög försiktighet ger färre synar, fler pass och färre slag |
| `statistics_trust` | Statistiktilltro | Hur mycket tärningarna väger mot bordets bild: 1 = bara tärningarna, 0 = bara bilden |
| `unpredictability` | Oförutsägbarhet | Hur mycket spelaren varierar sitt spel för att vara svår att genomskåda: slumpmarginal i värderingarna och chansen att avstå titten |
| `opponent_profiling` | Motståndarprofilering | Hur mycket spelaren använder information om andras tidigare spel |
| `förutseende` | Förutseende | Hur mycket av platsen som vägs in: att den som sitter efter kan veta om påståendet håller |
| `minne` | Minne | Hur många avslöjade påståenden bakåt motståndarbilden byggs på; tomt = hela serien |

Spelarna står i `spelare/<nyckel>.yaml`: namn, beskrivning och två pekare, en
till en **profil** och en till en **speltaktik**. Profilen i
`profiler/<nyckel>.yaml` bär bara talen: de fyra andelarna och de två valfria
förmågorna `förutseende` och `minne`. Utan dem spelar profilen utan förutseende
och minns hela serien. Pekarna är fria — två spelare kan dela profil, och samma
speltaktik kan spelas med olika tal.

Speltaktiken står i `taktiker/<namn>.yaml`, bastaktiken i
`taktiker/default.yaml`, och där ligger också de tal som styr uträkningen och
flaggan `bluffkliv`. Ändrar du ett tal där ändras spelet vid nästa serie, utan
kodändring; räkneregeln själv bor i `meier/policy.py`. Ett test kräver att filen
och koden ger samma beslut, så att de inte kan glida isär.

Bluffandet är **inte** en parameter, och grundtaktiken bluffar inte alls. Den
säger vad tärningarna visar. Bluffar förekommer bara när regeln tvingar fram dem:
den som slår måste höja över det som står, och då blir en del påståenden osanna
vad spelaren än vill.

Skilj på tre saker:

- Egen profil — spelarens egna sex profilvärden.
- Motståndarprofil — spelarens *gissning* om en annan spelares benägenhet att
  syna och att bluffa, byggd enbart på offentligt beteende
  (`OpponentProfile`).
- Motståndartyp — kort etikett som sammanfattar motståndarprofilen,
  exempelvis "bluffbenägen".

En spelare får aldrig veta en motståndares verkliga parametrar. Bedömaren
(`OpponentReader`) gissar, och gissningen kan vara fel.

`BASE` kallas grundtaktik: den kalla grundstrategin utan motståndarbild.

Registret (`ROSTER`) sätter värdena. Det är två baslinjer (Axel, Berit), tre
varianter som skiljer sig i en dimension var (Cecilia, David, Elsa), två beräknande
(Filip, Görel), en profil vid det uppmätta optimumet (Helge), två par som skiljer
sig i en enda sak (Inga från Helge i bluffens väg, Johan från David i minnets
längd) och slumpspelarna:

| Nyckel | Namn | Profil | Speltaktik | Försiktighet | Statistiktilltro | Oförutsägbarhet | Motståndarprofilering | LLM | Roll |
|---|---|---|---:|---:|---:|---:|---|---|
| `axel` | Axel | `grund` | `default` | 0,50 | 0,50 | 0,20 | 0,00 | nej | Grundtaktiken; referens utan LLM |
| `berit` | Berit | `grund` | `tålmodig` | 0,50 | 0,50 | 0,20 | 0,00 | ja | Samma tal som Axel, men med LLM |
| `cecilia` | Cecilia | `försiktig` | `misstänksam` | 0,80 | 0,50 | 0,20 | 0,50 | ja | Lyfter försiktigheten |
| `david` | David | `bordsläsare` | `oberäknelig` | 0,50 | 0,20 | 0,20 | 0,80 | ja | Läser bordet: låg statistiktilltro, hög profilering |
| `elsa` | Elsa | `oförutsägbar` | `kallhamrad` | 0,50 | 0,50 | 0,80 | 0,50 | ja | Lyfter oförutsägbarheten |
| `filip` | Filip | `studie` | `beräknande` | 0,502 | 0,479 | 0,318 | 0,42 | ja | Studiens beräknande tal |
| `görel` | Görel | `studie_variation` | `beräknande` | 0,4964 | 0,4842 | 0,3942 | 0,4028 | ja | Samma studie, med mer variation |
| `helge` | Helge | `optimum` | `beräknande` | 0,35 | 0,40 | 0,10 | 0,05 | ja | Det uppmätta optimumet |
| `inga` | Inga | `optimum` | `listig` | 0,35 | 0,40 | 0,10 | 0,05 | ja | Helges tal; `listig` lägger bluffen där en ärlig höjning skulle ligga |
| `johan` | Johan | `kortminne` | `oberäknelig` | 0,50 | 0,20 | 0,20 | 0,80 | ja | Davids tal och taktik; `minne` 20 korta minnet |
| `slump1` | Slumpen 1 | `slump` | `default` | 0,50 | 0,50 | 0,50 | 0,50 | ja | Slumpspelare; drar om allt |
| `slump2` | Slumpen 2 | `slump` | `default` | 0,50 | 0,50 | 0,50 | 0,50 | ja | Slumpspelare; drar om allt |
| `slump3` | Slumpen 3 | `slump` | `default` | 0,50 | 0,50 | 0,50 | 0,50 | ja | Slumpspelare; drar om allt |
| `slump4` | Slumpen 4 | `slump` | `default` | 0,50 | 0,50 | 0,50 | 0,50 | ja | Slumpspelare; drar om allt |

Tabellen visar de fyra andelarna. De två sista profilvärdena står i profilens
block och är valfria:
alla har `förutseende` 0,0, och alla minns hela serien utom Johan, som minns de
senaste 20 avslöjandena per motståndare.

Fyra av profilerna delas: Axel och Berit pekar båda på `grund`, Helge och Inga på
`optimum`, och alla fyra slumpspelarna på `slump`. Axel och Berit har alltså
exakt samma parametrar; de skiljer sig i beslutsmotorn (regler mot LLM) och i
speltaktik (`default` mot `tålmodig`). Alla tre varianterna använder en motståndarbild,
men David väger den tyngst: statistiktilltro 0,20 och profilering 0,80, alltså
0,80 på bilden mot 0,50 hos de andra. Profileringen biter bara genom
statistiktilltron: ju mer spelaren litar på tärningarna, desto mindre hörs
bilden.

Helge är den enda profilen som inte är byggd ur en idé om spelet utan ur en
mätning: simuleringsstudien pekade ut försiktighet kring 0,35,
statistiktilltro kring 0,4, låg oförutsägbarhet och nästan ingen
motståndarprofilering. Han spelar Filips och Görels speltaktik, så det som
skiljer honom från dem är talen.

Bilden byggs åt alla, även åt Axel och Berit. Vikten 0 betyder att bilden
aldrig lämnas till spelaren — den finns i loggen och i analysen, men spelet är
oförändrat.

Samma tabell i klartext, som webbappen visar den:

- Axel – Väger risk mot vinst, väger in tärningarna och spelar förutsägbart;
  bedömer men använder det inte
  (försiktighet 50 %, statistiktilltro 50 %, oförutsägbarhet 20 %,
  motståndarprofilering 0 %).
- Berit – Väger risk mot vinst, väger in tärningarna och spelar förutsägbart;
  bedömer men använder det inte
  (försiktighet 50 %, statistiktilltro 50 %, oförutsägbarhet 20 %,
  motståndarprofilering 0 %).
- Cecilia – Undviker risk nästan alltid, väger in tärningarna och spelar
  förutsägbart; bedömer motståndarna
  (försiktighet 80 %, statistiktilltro 50 %, oförutsägbarhet 20 %,
  motståndarprofilering 50 %).
- David – Väger risk mot vinst, litar på bordet och spelar förutsägbart;
  bedömer motståndarna noga
  (försiktighet 50 %, statistiktilltro 20 %, oförutsägbarhet 20 %,
  motståndarprofilering 80 %).
- Elsa – Väger risk mot vinst, väger in tärningarna och byter spel hela
  tiden; bedömer motståndarna
  (försiktighet 50 %, statistiktilltro 50 %, oförutsägbarhet 80 %,
  motståndarprofilering 50 %).
- Filip – Väger risk mot vinst, väger in tärningarna och varierar sig lite;
  bedömer motståndarna
  (försiktighet 50 %, statistiktilltro 48 %, oförutsägbarhet 32 %,
  motståndarprofilering 42 %).
- Görel – Väger risk mot vinst, väger in tärningarna och varierar sig lite;
  bedömer motståndarna
  (försiktighet 50 %, statistiktilltro 48 %, oförutsägbarhet 39 %,
  motståndarprofilering 40 %).
- Helge – Tar gärna chanser, lutar åt bordet och spelar förutsägbart; bedömer
  motståndarna lite
  (försiktighet 35 %, statistiktilltro 40 %, oförutsägbarhet 10 %,
  motståndarprofilering 5 %).
- Inga – Beräknande som Helge, men lägger bluffen där en ärlig höjning skulle
  ligga; bedömer motståndarna lite
  (försiktighet 35 %, statistiktilltro 40 %, oförutsägbarhet 10 %,
  motståndarprofilering 5 %).
- Johan – Som David, men minns bara de senaste avslöjandena om varandra;
  bedömer motståndarna noga
  (försiktighet 50 %, statistiktilltro 20 %, oförutsägbarhet 20 %,
  motståndarprofilering 80 %).
- Slumpen 1–4 – mallen säger Väger risk mot vinst, väger in tärningarna och
  varierar sitt spel; bedömer motståndarna
  (försiktighet 50 %, statistiktilltro 50 %, oförutsägbarhet 50 %,
  motståndarprofilering 50 %).
  Vid spel är det de dragna talen som gäller, inte mallens.

Profilen `slump` är en **mall**, inte en talkropp som spelas. Talen står där för
att filen ska vara komplett; vid spel dras de om (se nedan), och då är det de
dragna värdena som gäller.

Klartexten räknas fram ur siffrorna av `describe_params()`. Den är en
presentation av tabellen, inte en egen sanning: ändrar du en parameter ändras
meningen.

Siffrorna är ett underlag för en profil, inte en formel. De beskriver
hur en människa brukar spela, och beskrivningen går in i LLM:ens prompt
(`meier/agents/profile_text.py`). Modellen väljer sedan själv bland de lagliga
dragen. Reglerna ägs av koden (`meier/legality.py`); taktiken ägs av modellen.

### Slumpspelarna

En slumpspelare är en plats vid bordet där varken profilen eller speltaktiken
är bestämd i förväg. Vid spel dras profilens fyra tal jämnt mellan 0 och 1, och
taktikens nio tal inom de rimliga intervallen i `docs/styrfiler.md` avsnitt 4,
allt med två decimaler (`meier/slump.py`). Taktikreglerna dras inte: alla
slumpspelare spelar de regler som taktikfilerna har i dag, och bara `bluffkliv`
lottas mellan de två värdena.

När draget görs skiljer de två lägena:

- **En match** drar nytt varje gång. Spelaren är en ny spelare varje match.
- **En serie** drar **en gång**, innan första matchen, och behåller värdena hela
  serien. Annars vore seriens siffror ett medelvärde över slumpade profiler.

Draget är inte seedat: en match går inte att spela om med samma profil. Det som
går att läsa efteråt är vad som faktiskt gällde. Varje post i protokollet bär
spelarens tal, taktikens namn (`taktik`) och en flagga för att profilen
drogs (`slump`). Kvittot — fliken En match och fliken Matchserie — skriver ut
samma sak som ren text, att kopiera och spara.

Slumpspelarna är inte med när appen startar. De klickas i i fliken Spelarna,
så att en serie inte blir fullt bord utan att någon bett om det.

Axel har ingen LLM med flit — han är referensen som de andra mäts mot. Hans
taktik innehåller ingen LLM. Däremot behöver hans enskilda drag inte
vara reproducerbara ner på slumpnivå.

Hela modellen, med formler och mätvärden, står i
[`docs/agent-model.md`](docs/agent-model.md).

## Interaktiv spelsession

I webbappen finns fliken "En match":

1. Klicka Ny session. Slumpen avgör spelordningen och vem som börjar.
2. Ett steg visas i taget. Klicka Ett drag för att utföra det,
   Till slut på omgång för att köra fram till omgångens slut (en syn eller en
   ny omgång), Till syn för att spela hela vägen fram till en syn, eller
   Hela matchen för att spela klart tills en vinnare står kvar.
3. Flödet följer reglerna:
   - Den som börjar slår och tittar i smyg, sedan säger ett påstående.
   - Nästa spelare slår (skakar sina egna tärningar på nytt, **får lyfta på
     locket och titta på dem** och säger sedan ett högre påstående), synar eller
     skickar vidare. Att avstå från att titta är ett eget val, ett *påstående
     utan att titta*, som hör till fintaktiken.
   - Kommer bägaren ett helt varv tillbaka till den som påstår måste denne höja.
     Tärningarna slås då om, och den som påstår får själv välja att titta på dem eller
     påstå utan att titta. Är påståendet Meier slår den som påstår i stället om och börjar en ny omgång.
   - Vid en syn lyfts locket. Visar tärningarna lägre än påståendet förlorar
     den som ansvarar för påståendet ett liv (den som sa det senast, eller skickade
     vidare och tog över ansvaret), annars den som synade. Meier kostar dubbelt.

Loggen byggs nedåt: äldst överst, nyast nederst. Varje omgång börjar med en
rad för tärningsutfallet (indata) med tärningssymboler. Därefter följer en rad
per svar – bara siffran som sägs, eller Synar / Slår / Skickar vidare
/ Höjer. Inga repliker visas. Vid en syn visas resultatet och en egen rad om
vem som förlorade hur många liv. Direkt efter den raden visas en
livsställning med hur många liv varje spelare har kvar (och vilka som är
ute). När matchen är slut läggs en sista rad till i loggen som säger vem som
vinner, och en grön rad högst upp i sessionen visar vinnaren. Livsställningen
syns också fortlöpande i spelordningen.

Knappen "Ett drag" ligger i loggen, direkt under det senaste
tärningsutfallet. Den utför steget så att nästa rad läggs till.

> Obs: Grinden (att varje steg måste bekräftas) är till för att vi ska
> kunna kontrollera att allt fungerar. Till syn, Till slut på omgång och
> Hela matchen kör flera steg utan att du behöver trycka. En hel match är
> många LLM-anrop, så Hela matchen kan ta en stund; knapparna är låsta
> medan anropet kör.

## Matchserie och statistik

Fliken Matchserie låter spelarna möta varandra i många matcher i följd. Varje
match körs från första slag till dess att en spelare står kvar som vinnare. Efter
serien visas en sammanställning per spelare: vinster, vinstprocent, bluffrekvens,
höjningar, synar och hur ofta synen lyckas. Under sammanställningen listas varje
match (klicka för detaljer) och hela protokollet kan laddas ner som JSONL.

Serien har två val för LLM:en, och ingen LLM används som standard: **LLM väljer
dragen** och **LLM bedömer motståndarna** är båda av. Utan LLM spelas serien med
spelarnas grundtaktik och sekreterarens aritmetik, utan anrop och utan
kvotförbrukning — fort och reproducerbart. De går att kryssa i var för sig, och
det är poängen: att välja drag med LLM men räkna bilden (eller tvärtom)
skiljer de två posterna åt i statistiken. Med LLM på kostar en match omkring
hundra anrop, och bedömningen står för en liten del av dem.

**Bordet minns mellan matcherna.** Spelarna bär med sig vad bordet redan
avslöjat in i nästa match, och protokollet märker varje sådan match med
`memory`. Minnet hör till bordet, så serien spelas i ordning — en match i taget.
Det finns inget val: en serie är en serie på samma bord.

Protokollet är byggt för efteranalys, och formatet beskrivs i
`meier/protocol.py`. Varje match är ett JSON-objekt med `schema` och `version`:

- `mode`: `policy`, `llm` eller `mixed` – vem som fattade besluten,
- `memory`: sant när bordet bars vidare från förra matchen i serien. Nya serier
  spelar alltid med minne; äldre loggar kan sakna fältet eller ha det satt till
  falskt, för matcher som började på ett nytt bord,
- spelarna med roll, namn och förmågor, spelordningen och vem som började,
- vinnaren, antalet omgångar (`rounds`), kvarvarande liv och utslagsordningen,
- `round_rows`: en rad per omgång med tärningarna vid start och slut, antal slag,
  åtgärder, synar, förlorade liv, första och sista påståendet och hur omgången tog
  slut (`syna`, `omkast`, `varv` eller `slut`),
- `events`: varje åtgärd med spelare, roll, tärningsutfall, påstående, om
  spelaren hade tittat (och om påståendet var sant eller en bluff), tidigare
  påstående, livsställning och omgångsnummer. Regelspelare får dessutom
  `options`: de drag den vägde, med väntevärde före slumpen (`base`) och efter
  (`value`), samt `belief`, `best_action`, `best_value` och `noise_cost` – vad
  oförutsägbarheten kostade i väntevärde,
- `player_stats`: per spelare antal påståenden, slag utan att titta, bluffar,
  sanningar, synar, höjningar, förlorade liv och om spelaren slogs ut,
- `reads`: vad spelarna trodde om varandra när matchen var slut, en rad per
  spelare med en profil per motståndare (syn- och bluffbenägenhet,
  förutsägbarhet, etikett, säkerhet, källa) **och** `evidence`: sekreterarens
  råa räkning (synliga påståenden, avslöjanden, beslut). Utan den går det inte
  att skilja "bedömde fel" från "hade knappt sett något". Det är den enda bilden
  som sparas: spelarna bedömer varandra en gång per match, vid slutet, så det
  finns ingen lägesbild per omgång att spara.

Fält som betyder "inget" skrivs inte alls. Det halverar filstorleken, och den
som läser ska tolka en saknad nyckel som just "inget". `False` och `0` behålls,
eftersom de är påståenden om världen.

JSONL är valt med flit: en post per rad går att skriva medan serien pågår, går
att läsa med ögat och diffa i git, och kan läsas direkt av SQLite, DuckDB eller
pandas utan konvertering. Loggen är **källan**; analystabellerna byggs ur den.

Protokollversionen höjs när formen ändras, och äldre poster läses inte alls.
Loggen är arbetsmaterial, inte en historik som måste tolkas i all evighet: en
tyst feltolkning skulle ge trovärdiga men felaktiga siffror. En logg från en
äldre version visas därför som 0 matcher i listan och hoppas över när den läses
in.

### Spara loggen automatiskt till GitHub

En lång serie kan avbrytas om miljön startar om. Protokollet skrivs därför
radvis till disk under serien, i en separat klon av ett loggrepo. Filen heter
`ÅÅÅÅ-MM-DD-TTMMSS.jsonl`, så varje serie blir en egen fil med datum och
klockslag. Även om servern dör mitt i serien finns de färdiga matcherna kvar på
disken.

Incheckningen (commit + push) sker en gång, när serien är klar. Tidigare
checkades filen in efter varje match, vilket gav en commit per match med nästan
hela filen i varje — en serie på 333 matcher blev 115 MB fördelat på 333
commits, och loggrepet växte till flera gigabyte. Checkas serien av i förtid
checkas det som skrivits in ändå.

En logg som passerar 90 MB checkas inte in alls. GitHub avvisar filer över
100 MB, och en sådan fil i historiken blockerar varje senare push. Filen ligger
kvar på disken och statusraden säger till.

Ett push-fel stoppar aldrig körningen; felet rapporteras i statusfältet och
loggen ligger kvar i den lokala klonen. Om ingen token finns sparas serien
lokalt i stället.

Ställ in servern med:

| Variabel | Betydelse | Standard |
|---|---|---|
| `MEIER_LOGS_DIR` | katalog för klonen av loggrepet | `/workspace/meier-logs` |
| `MEIER_LOGS_REPO` | loggrepet på GitHub | `aieuren/meier-simulator-logs` |
| `MEIER_LOGS_TOKEN_FILE` | fil med åtkomsttoken | `/workspace/meier-secrets/logs.token` |
| `MEIER_LOGS_PUSH` | `0` stänger av automatisk push | `1` |

Använd en fine-grained token som bara har Contents: Read and write på
loggrepet. Lägg den i en fil utanför kodrepet (t.ex.
`/workspace/meier-secrets/logs.token`, rättigheter `600`), så att den överlever
omstarter. Loggrepet är avsiktligt skilt från kodrepet, så att en token som
läcker via webbappen bara kan skriva loggar – aldrig kod.

### Få resultatet incheckat

Filen skrivs radvis medan serien spelas och checkas in i loggrepet när serien
är klar. Se avsnittet om loggrepet ovan.

## Matchanalys

Fliken Matchanalys låter dig borra vidare i insamlat matchmaterial. Under
Välj datakällor markerar du de matchloggar som redan checkats in i
loggrepet. En markerad logg läses in direkt, och avmarkerar du den tas den ur
analysen igen. Listan har den nyaste serien överst, och varje rad visar datum
och tid, antal matcher och filens storlek. Storleken avgör om loggen kan checkas
in (gränsen är 90 MB) och hur tung den är att läsa in. Samma sak gäller listan i
Simuleringsanalys. Knappen
Uppdatera listan hämtar nya loggar från fjärren. Flera loggar sammanställs
tillsammans, så att du kan bygga en stor datamängd över tid, från flera
körningar.

Varje rad har också en liten knapp, Ta bort, som raderar just den loggen.
Knappen frågar en gång extra och raderar sedan filen på riktigt: den tas bort ur
loggrepet, checkas in och pushas, alltså även på GitHub. Borttagningen går inte
att ångra. En lokal serie (som aldrig kom in i loggrepet) raderas bara från
disk. Serien som fliken Matchserie pekar på släpps samtidigt, så att fliken inte
letar efter en fil som är borta.

Därefter ställer du frågor i fritext under Ställ frågor. Svaret byggs inte ur
en handskriven sammanställning utan ur **frågor mot materialets tabeller**. Du
kan också be om ett diagram: stapel, linje eller tabell. Diagrammen ritas som
ren SVG i webbläsaren, utan externa bibliotek.

Under **Frågeverktyg** ställer du frågan själv, utan modell. Du skriver
frågan som JSON – samma objekt som modellen använder – trycker Kör frågan och
får tabellen direkt: ingen väntetid och inga tokens. Resultatet går att rita som
stapel eller linje, och frågor du vill återanvända sparas i webbläsaren under ett
namn. En fråga som modellen körde i ett svar har knappen Öppna i frågeverktyget,
så du kan ta den, ändra ett filter och köra om. Felmeddelandet säger vilka
kolumner som finns i stället, så en felstavad kolumn går att rätta på plats.

Så går det till när du frågar i fritext:

1. Protokollen viks ut till fem tabeller (se nedan). Det görs en gång per
   inläst material.
2. Modellen får datamodellen – tabeller, kolumner och vad de betyder – och
   föreslår vilka frågor som behövs för att svara.
3. Frågorna körs här, på hela materialet. Modellen räknar aldrig själv.
4. Modellen får resultaten och skriver svaret. Gick en fråga inte att köra får
   den en omgång till med feltexten framför sig, så att den kan rätta
   kolumnnamnet i stället för att gissa.

Under svaret ligger **Frågor mot materialet**: varje fråga som kördes, med
resultatet. Siffrorna går alltså att räkna om för hand. Hela datamodellen står
under Datamodellen – vad du kan fråga om.

### Tabellerna

| Tabell | En rad per | Exempel på kolumner |
|---|---|---|
| `match` | match | `mode`, `rounds`, `winner`, `starter_won`, `calls`, `caller_wins`, `bluffs`, `tokens` |
| `player_match` | spelare och match | `role`, `position`, `caution`/`statistics_trust`/`unpredictability`/`opponent_profiling`, `bluff_rate`, `call_rate`, `call_success_rate` |
| `action` | spelåtgärd | `round`, `round_seq`, `action`, `claim`, `claim_steps`, `shown`, `claim_true`, `bluff`, `actor_lives`, `belief`, `ev_syna`, `ev_skicka`, `ev_sla`, `noise_cost` |
| `round` | omgång | `start_shown`, `end_shown`, `rolls`, `claims`, `calls`, `lives_lost`, `ended_by` |
| `read` | bedömare, motståndare och match | `bluff_by_band`, `predictability`, `call_confidence`, `bluff_confidence`, `guessed_caution`, `guessed_statistics_trust`, `guessed_unpredictability`, `guessed_opponent_profiling`, `true_predictability`, `predictability_error`, `caution_error`, `decisions_seen` |

Två kolumner är värda att peka på: `read.predictability_error` (skattning minus
sanning, alltså hur rätt spelarna bedömer varandra) och `action.noise_cost` (vad
oförutsägbarheten kostade i väntevärde). De fanns inte förut eftersom
underlaget inte fanns i loggen.

Frågorna är grupperingar, filter och mått mot de tabellerna, så en ny frågetyp
kräver ingen ny kod. Exempel på frågor som nu går att ställa:

- Bedömer spelarna varandra rätt? (`read` grupperat på `target`, med
  `mean(predictability_error)`)
- Lönar bluffar sig? (`player_match` grupperat på `role`, `mean(bluff_rate)`
  mot `mean(won)`)
- Synar man oftare tidigt i matchen? (`action` grupperat på `round`,
  `share(action == "syna")`)
- Hänger försiktighet ihop med synfrekvens? (`player_match`,
  `correlate(caution, call_rate)`)
- Vilket drag hade högst väntevärde när spelaren valde något annat?
  (`action`, `best_action` mot `action`)

Fyra saker är värda att veta:

- Modellen hittar inte på siffror: den föreslår frågor, och svaren räknas fram
  ur tabellerna. Behandla ändå slutsatserna som vägledning, särskilt vid litet
  underlag.
- Frågorna besvaras av samma LLM-uppkoppling som agenterna använder (se
  LLM-konfiguration). En fråga är två till tre modellanrop.
- Saknar tabellerna det frågan kräver visas en röd notis: *Underlaget räcker
  inte*, med vilken uppgift som fattas. Det är den signalen som säger vad
  loggen borde innehålla härnäst.

## Simuleringsanalys

Fliken Simuleringsanalys gör samma sak med simuleringskörningarna i stället för
matchserierna. Under Välj körningar markerar du de körningar som checkats in
under `simuleringar/` i loggrepet (och de lokala filer som ännu inte kommit dit).
Flera körningar sammanställs, och det är poängen: en enskild dragning säger
nästan inget, medan många dragningar säger något om profilen och taktiken.

Frågespråket är detsamma som i Matchanalys – filter, grupperingar och mått –
men tabellerna är andra, eftersom en simuleringsrad inte har några matcher. En
gruppering kan vara ett intervall: `{"col": "caution", "bin": 0.1}` delar in
försiktigheten i tiondelar och ger en kolumn `caution_bin` med etiketter som
`0.3–0.4`. Frågeverktyget fungerar likadant här, med simuleringskörningarnas
tabeller.

| Tabell | En rad per | Exempel på kolumner |
|---|---|---|
| `simulation` | simulering | `matches`, `lives`, `aborted`, `dropouts`, `players`, `duration_s`, `top_player`, `top_wins` |
| `sim_player` | spelare och simulering | `role`, `is_random`, `caution`/`statistics_trust`/`unpredictability`/`opponent_profiling`, `tactic`, `matches`, `wins`, `win_rate`, `bluff_rate`, `call_rate`, `call_success_rate` |

Exempel på frågor som går att ställa:

- Vilken taktik vinner mest? (`sim_player` grupperat på `tactic`,
  `sum(wins)` och `sum(matches)` – viktat per match, inte per dragning)
- Hänger försiktighet ihop med vinst? (`sim_player`,
  `correlate(caution, win_rate)`)
- Bluffar en taktik mer än en annan? (`sim_player` grupperat på `tactic`,
  `mean(bluff_rate)`)
- Hur fördelar sig försiktigheten? (`sim_player` grupperat på
  `{"col": "caution", "bin": 0.1}` med `count`)

Två saker skiljer sig från Matchanalys:

- Materialet är litet per körning: en körning med 5 simuleringar ger 5 rader i
  `simulation` och 25 i `sim_player`. Svaret säger till när underlaget inte
  räcker till en slutsats.
- Slumpspelarna är nya dragningar i varje simulering. Namnet `Slumpen 3` är
  alltså inte samma spelare två gånger, utan två dragningar. Jämför profiler och
  taktiker, inte personer.
- Vill du analysera i ett riktigt verktyg går tabellerna att exportera:
  `python -m meier.export meier-logs/*.jsonl --sqlite meier-logs.sqlite` (eller
  `--csv katalog`). Samma schema som appen använder, så en fråga som fungerar
  här fungerar där.

## API

| Metod | Väg | Beskrivning |
|---|---|---|
| GET | `/api/roles` | Roller och poängordning |
| POST | `/api/announce` | Givet tärningsutfall: spelarens svar |
| POST | `/api/decide` | Givet ett påstående: Syna, Slå eller Skicka vidare |
| GET | `/api/health` | Status och vald LLM-leverantör |
| POST | `/api/session/new` | Ny session: slumpad ordning, första slaget |
| GET | `/api/session` | Hela sessionens tillstånd och logg |
| POST | `/api/session/advance` | Ett drag: utför aktuellt steg |
| POST | `/api/session/round` | Kör flödet fram till omgångens slut |
| POST | `/api/session/run` | Kör hela flödet fram till en syn |
| POST | `/api/session/end` | Spela hela matchen klart till en vinnare |
| POST | `/api/session/stop` | Avsluta sessionen |
| POST | `/api/matches/run` | Starta en serie matcher i bakgrunden |
| GET | `/api/matches/status` | Läge och hittills spelade matcher för serien |
| GET | `/api/matches/summary` | Statistik för den senaste matchserien |
| GET | `/api/matches/download` | Ladda ner protokollet (JSONL) |
| GET | `/api/matches/logrepo` | Om loggrepet är redo för automatisk incheckning |
| GET | `/api/analysis/data` | Inläst material: antal matcher, källor, tabellrader och datamodell |
| GET | `/api/analysis/logs` | Lista loggar i loggrepet (med `games` och `loaded`) |
| POST | `/api/analysis/select` | Sätt inlästa loggar: valda läses in, övriga tas ur analysen (`names`) |
| POST | `/api/analysis/delete` | Ta bort loggar helt: ur loggrepet (commit + push) och från disk (`names`) |
| POST | `/api/analysis/ask` | Ställ en fråga mot materialet (svar, diagram och frågorna som kördes) |

En match är ett hundratal LLM-anrop och tar minuter, så en serie körs i en
bakgrundstråd. `POST /api/matches/run` svarar direkt, och klienten följer
framdriften med `GET /api/matches/status` (fältet `running` är `false` när allt
är klart). Fliken Matchserie pollar status var tredje sekund och visar
matcherna vartefter de blir klara.

Matcherna spelas i ordning, en i taget: bordet minns mellan matcherna, och
minnet får inte läsas i förväg.

### Långa körningar

En match tar några minuter, så en serie på tiotals matcher kan ta lång tid. Tre
saker avgör hur länge en körning får hålla på:

- Serien körs i bakgrunden. `POST /api/matches/run` svarar direkt och jobbet
  fortsätter i en tråd, oavsett om du stänger fliken. Du kan alltså starta en
  lång serie och komma tillbaka senare.
- Sandlådan har en inaktivitetsgräns. I Agent Canvas pausas en miljö som
  varit inaktiv en stund (runt 20 minuter). Pågående LLM-anrop och
  statuspollningen från en öppen flik håller den vaken. Lämna fliken öppen om du
  vill vara säker.
- Protokollet skrivs medan serien spelas. Varje klar match läggs till i
  JSONL-filen direkt, så ett avbrott mitt i serien förstör inte det som redan är
  klart. Ladda ner filen och fortsätt därifrån.

Behöver du en körning som garanterat får ta mer än en timme, kör du den utanför
Agent Canvas – koden är portabel. Sätt `GEMINI_API_KEY` och kör kommandoraden
i en egen terminal (eller med `nohup`):

```bash
export GEMINI_API_KEY=...
python -m meier.cli match --count 60 --out matcher.jsonl
```

Exempel:

```bash
curl -X POST http://localhost:12000/api/announce \
  -H "Content-Type: application/json" \
  -d '{"die1": 2, "die2": 5, "role": "david"}'

# Starta 10 matcher i bakgrunden och följ dem
curl -X POST http://localhost:12000/api/matches/run \
  -H "Content-Type: application/json" -d '{"count": 10}'
curl http://localhost:12000/api/matches/status
```

## LLM-konfiguration

Agenterna använder Google Gemini. Sätt nyckeln och kör:

```bash
export GEMINI_API_KEY=...                # Google Gemini
export MEIER_MODEL=gemini-3.1-flash-lite # valfritt
python -m uvicorn meier.web.app:app --port 12000
```

Nyckeln kan också ligga i en fil: `$MEIER_SECRETS_DIR/gemini.key` (standard
`MEIER_SECRETS_DIR` är `/workspace/meier-secrets`). Det är så `run.sh` gör.

Anropen går till det OpenAI-liknande `https://generativelanguage.googleapis.com/v1beta/openai`.

Gemini är den enda leverantören. Lägg inte till någon annan; se AGENTS.md.

Saknas nyckeln avbryts anropet med ett tydligt fel. Det finns ingen
återfallsväg till OpenHands agent-servern: varje anrop där startar en egen
konversation, vilket fyllde konversationskatalogen under en match.

Miljövariabler:

| Variabel | Betydelse |
|---|---|
| `GEMINI_API_KEY` / `GOOGLE_API_KEY` | Gemini-nyckel |
| `MEIER_MODEL` | Modellnamn |
| `MEIER_FALLBACK_MODELS` | Reservmodeller, kommaseparerade. Används när den primära svarar 503 (överbelastad). `run.sh` sätter `gemini-flash-lite-latest,gemini-3.5-flash-lite` |
| `MEIER_BASE_URL` | Egen bas-URL för HTTP-anropet |
| `MEIER_SECRETS_DIR` | Katalog med nyckelfilen `gemini.key` |
| `MEIER_MAX_RPM` | Tak för anrop/minut (0 = av; standard 15) |

> Obs (Agent Canvas): startas miljön om försvinner de globalt installerade
> paketen – kör `pip install -r requirements.txt` igen.

### Vad ett svar kostar i tokens

Klienten sparar tokenräkningen från senaste anropet i `LLMClient.last_usage`
(`prompt_tokens`, `completion_tokens`, `total_tokens`). Mätningar mot Gemini
(`countTokens`) på en match med fyra spelare:

- Systemprompten är 1 297 tokens: regler, beslöskriterier och spelstil. Den är
  likadan i varje anrop för samma spelare, alltså ett mål för cachelagring.
- Användarprompten är 536 tokens i det tyngsta läget: situation, bord, odds och
  lagliga val.
- Att be modellen om fältet `reasoning` kostar extra utdata-tokens.
- En match gör 100–200 anrop. Historiken är därför begränsad till tre omgångar
  och en lång omgång kortas i mitten.

### Vad prompten innehåller

LLM-spelaren får en systemprompt och en användarprompt per beslut.

Systemprompten (`meier/agents/rules_text.py` och `profile_text.py`):

1. **Roll och spelstil.** Profilens sex profilvärden som löpande text, plus en rad
   per värde om vad det betyder för draget ("Syna: …").
2. **Regler.** Ordningen, att par slår singlar, ett varvs fyra steg och vad
   spelaren inte ser.
3. **Så fattar du beslut.** Vad ett drag är värt: matchen före omgången, synen
   som ett vad om ett liv, Meier som dubbel kostnad, bluffen som medel och inte mål.

Användarprompten (`meier/agents/strategic.py`):

- **Situationen** — vems tur, påståendet, egna liv, och hur påståendet restes
  (öppning, tittad, otittad eller framtvingad höjning).
- **Bordet** — omgångsnummer, allas liv och de senaste tre omgångarna med
  avslöjade tärningar. Bara offentlig information, se `meier/tableview.py`.
- **Vad en syn är värd** — tärningarnas sannolikhet, livskostnaden och brytpunkten.
- **Lagliga val** och svarsformatet JSON.

## Tester

```bash
python -m pytest tests/ -q
```

Testerna täcker regelmotorn (poängordning, påståendejämförelse, syn-avgörande, Meier
dubbelt) och agentens logik med en fejkad LLM – inga riktiga modellanrop behövs.

## Projektstruktur

```
meier/
  rules.py            Regler: poängordning, jämförelse, syn, slumpat slag
  llm.py              LLM-klient (Google Gemini)
  session.py          Spelmotorn: fullt flöde, logg och hela matcher
  match.py            Batchkörning av många matcher + statistik (JSONL)
  protocol.py         Protokollformatet: schema, version, kompaktering, omgångsrader
  tables.py           Analystabeller ur protokollen + SQLite/CSV-export
  query.py            Frågespråket: filter, grupperingar och mått mot tabellerna
  export.py           Kommando: protokoll → SQLite eller CSV
  analysis.py         Analys: datamodell + LLM som ställer frågor och svarar
  simanalys.py        Samma analys för simuleringskörningarna (egna tabeller)
  cli.py              Kommandoradsgränssnitt
  opponents.py        Motståndarprofilen: statistik och klartext
  slump.py            Slumpspelarna: profilen och taktiken dras om
  kvitto.py           Kvittot: profilerna och resultatet som ren text
  legality.py         Reglerna: vilka påståenden och svar som är lagliga
  policy.py           Räkneregeln för regelspelaren (Axels läge)
  taktik.py           Läser och prövar spelare/, profiler/ och taktiker/
  agents/
    base.py           Agent-grundklass och roll
    roster.py         De nio spelarna, inlästa ur spelare/, profiler/ och taktiker/
    strategic.py      Spelaren: LLM:en väljer bland lagliga drag
    profile_text.py   Profilen som text till prompten
    reader.py         Bedömer motståndarna med LLM
    player.py         Meier-spelaragenten (enkelt gränssnitt)
  web/
    app.py            FastAPI-app
    static/           Frontend (HTML/CSS/JS)
spelare/              En fil per spelare: namn, beskrivning och två pekare
profiler/             En fil per talkropp: de fyra andelarna och förmågorna
taktiker/             Speltaktik: talen och taktikreglerna
tests/                Enhetstester
```
