# AGENTS.md

Repository memory for the Meier AI-agent project.

## Läs detta först: två regler agenten brutit mot

1. **Du bygger simulatorn. Du spelar inte.** Starta ingen serie för att välja
   ett tal, trimma en speltaktik eller se vilken stil som vinner. Det gäller
   även när uppdraget är att lägga till en spelare: talen kommer från
   användaren. Får du inga tal, fråga — mät inte fram dem.
2. **Hittar du något som ser fel ut: säg det. Ändra det inte.** En bugg, en
   motsägelse i dokumentationen, ett tal som beter sig bakvänt — det rapporteras
   i chatten med vad, var och varför. Användaren avgör om det ska ändras och i
   vilken riktning.

Båda bröts 2026-11-27 i samma uppdrag, och båda stod redan i den här filen i
avsnitten "Vi bygger en simulator, inte en bra taktik" och "Fråga eller uppdrag".
Det som saknades var inte principen utan att den gällde mitt i ett uppdrag:
agenten hade fått i uppdrag att lägga till en spelare och lade då till egna
mätningar och egna rättelser på vägen. Uppdragets rand är inte en licens.

## LLM-provider: Gemini only (beslut, läs detta först)

**Gemini är den enda LLM-leverantören. Anthropic/Claude används inte.**

Detta är ett fattat beslut, inte en tillfällig avsaknad av nyckel. Frågan har
kommit upp tre gånger och svaret är nej varje gång. Anthropic stödet byggdes,
provades och togs bort 2026-11-08. Ta inte upp det igen och föreslå det inte som
en lösning på kvotproblem. Lägg inte tillbaka providern, nyckelvariabeln, en
`anthropic.key` eller ett Anthropic-kodspår i kod, tester eller dokumentation.
Bara om användaren själv uttryckligen ber om Anthropic ska det byggas.

**När Gemini-kvoten tar slut:** vänta tills den fylls på igen. Ett 429 är inte
ett skäl att byta leverantör.

Kvoten på fri nivå är **500 anrop per dygn** för `gemini-3.1-flash-lite`, plus
15 anrop/minut. Det som brukar slå till i en matchserie är dygnstaket, och då
hjälper ingen väntan på minuter. Google skriver själv hur länge det är kvar, som
`Please retry in 5h38m11s`. Klienten läser den tiden och avbryter direkt:
`_QuotaExhausted` gör inga omförsök, och feltexten säger "Kvoten fylls på om
5 tim 38 min". Ser du det meddelandet är det bara att vänta.

Räkna med att en match med språkmodell gör **ca 80 anrop** (mätt i loggarna:
76, 80 och 88 anrop för 11–12 omgångar med fyra LLM-spelare, ~97 000 tokens per
match). 500 anrop per dygn räcker alltså till ungefär **6 matcher**. Den äldre
siffran "ca 20 anrop per match" var per spelare, inte per match. Kör då
`--no-llm` (snabb, deterministisk, ingen kvot) eller färre matcher.

Valet finns som **två oberoende brytare** i webbgränssnittet, på flikarna
Matchserie och En match: "LLM väljer dragen"
(`decide_with_llm`) och "LLM läser motståndarna" (`read_with_llm`). Båda är
**av som standard** i rutsymbolen (2026-11-28): vägen framåt är de icke-LLM-
spelarna, och serien ska gå att köra utan kvot. De går att sätta var för sig, och
det är hela poängen — regler kan välja dragen medan modellen läser, och tvärtom.
I API:t (`MatchRequest`) är default `True` för uttryckliga anropare; gränssnittet
skickar alltid explicita värden. CLI:t motsvarar `--no-llm` (båda av) och
`--rules-decide` (bara dragen av).

Bordet minns alltid mellan matcherna (2026-11-30): varje match bär med sig vad
bordet redan avslöjat, protokollet märks med `memory: true`, och serien spelas i
ordning — en match i taget, eftersom minnet hör till bordet. Valet och
`workers`-fältet är borta ur UI, API och CLI; `run_matches` spelar alltid på ett
bord. Fältet `memory` finns kvar i protokollet för äldre loggar, där serier
kunde spelas utan minne.

Etiketten för `slå` är "slår om och säger", inte "slår". Att slå är att skaka
bägaren på nytt och säga ett högre påstående; "slår 64" läses som att spelaren slog
64 med tärningarna. Samma formulering används i CLI:t.

Signalen är `/api/health` (provider `gemini`) och `LLMError` med väntetiden.
`summarize` skickar med de faktiska feltexterna i `failed.messages` (högst tre,
dubbletter borttagna), inte bara typen i `failed.reasons`. Typen "llm" säger
bara att något gick fel; kvotbrist, nätverksfel och modellfel kräver olika
åtgärder, så orsaken måste synas i sammanställningen.
`tests/test_llm_retry.py` vaktar dygnstakslogiken och
`tests/test_docs.py` vaktar att inget spår av den bortvalda leverantören
smyger tillbaka.

## Fråga eller uppdrag: ändra bara det som efterfrågas

Användaren bad om den här regeln uttryckligen (2026-11-26), och skärpte den
samma dag efter att agenten svarat på en fråga och sedan ändrat koden.

**Läs verbet innan du rör något.** Utan verb som säger åt dig att ändra något,
ändrar du inget.

- **Fråga** (var, hur, varför, hur många, vad händer om, "hur borde det se
  ut") — svaret är hela leveransen. Ingen kod, inga tester, inga dokument,
  ingen commit, ingen PR, ingen omstart.
- **Uppdrag** (lägg till, fixa, kör, starta, ta bort, skriv in, byt ut) — ändra
  just det, och bara det.
- **Oklart** — fråga. En fråga till kostar en tur; en orörd commit kostar
  användarens beslut.

Beröm är inte ett uppdrag, och en inbjudande fråga är fortfarande en fråga.
Utförligare, med ett exempel: "Fällor vid frågor" längre ner.

**Blandade meddelanden delas upp (2026-12-21).** "Ja tack" på ett förslag är ett
uppdrag. Frågan som kommer i samma andetag är fortfarande en fråga. De två
levereras olika: uppdraget som kod, frågan som text. Att svaret på frågan råkade
vara lätt att bygga ändrar inte vilket slag det är. Frågan "hur skulle det kunna
se ut?" besvaras med en skiss, och sedan väntar du på "gör det".

Det var felet 2026-12-21: användaren sade ja till ett regelbyte och frågade
samtidigt hur det skulle se ut i styrfilen. Regelbytet byggdes rätt, men frågan
byggdes också, fast den bara skulle besvaras.

## Terminologi: `docs/begrepp.md` gäller innan du skriver

Användaren bad om den här regeln uttryckligen (2026-11-26): orden vi en gång
bytt ut ska inte tillbaka, och nya ord ska in i listan.

- Läs `docs/begrepp.md` innan du skriver prosa, promptar, gränssnittstext eller
  commit-meddelanden. Står ordet i andra sektionen använder du ersättningen.
- Ett ord vi kommer överens om i en tråd åker in i listan i samma ändring som
  inför det, även när det bara byts på ett ställe.
- Byter vi ord flyttas det gamla till andra sektionen med ersättningen bredvid.
  Rader stryks aldrig.
- `tests/test_begrepp.py` vaktar formen och de entydiga orden (språkmodell,
  utvärderingsläge, läsförmåga, läsanrop, läsa/läsare/läsning om motståndare,
  hållare, blint, brytare, lättläst, runda, persona/personlighet, livsöverskott
  och livsvärde) i dokument, kod, gränssnitt och tester.
- Omgång är enheten. Ett varv är bara att bägaren går laget runt med samma
  påstående. Kommer bägaren ett helt varv tillbaka får den som satte påståendet
  inte skicka vidare: den måste syna eller höja (regel 2026-12-21). Ett Meier-varv
  är när den spelaren väljer att slå om i stället — det avslutar omgången utan att
  kosta liv.
- En **spelare** är ett namn, en beskrivning och två pekare: en till en
  **profil** och en till en **speltaktik**. Profilen är de fyra profilvärdena
  (`försiktighet`, `oförutsägbarhet`, `motståndarkoll`, `minne`) och ingenting
  annat; speltaktiken är en mall och dess tal. De två är oberoende, och en delad profil är ett giltigt val. "Persona" och
  "personlighet" är bortlagda ord (2026-12-03), och `personality.py` heter nu
  `profile_text.py`.
- Spelaren gäller hela matchen och hela serien. Parametrar och speltaktik får
  ändras för en spelare, men bara som en **konfiguration** mellan serier —
  aldrig under en match eller en pågående serie.
- Speltaktiken gäller båda motorerna: för en regelspelare räknar mallen fram
  draget, för en LLM-spelare avgränsar samma mall vilka drag som bjuds. Se
  `docs/agent-model.md` 9.1.
- **Ingen seedning.** Vi kör inte om enskilda matcher; underlaget är serien och
  statistiken över tid. Lägg inte till `--seed` eller ett `seed`-fält i
  protokollet, inte ens för testbarhetens skull — testerna använder skriptade
  agenter i stället.
- Ordlistan är satt: skickat vidare och fullt varv, omgång betyder spel fram till
  en syn eller ett Meier-varv, bluff i stället för lögn, och bordet i stället för
  population eller global. Utgångsvärdet hör till påståendet: hur ofta
  tärningarna inte når upp till det, innan bordet visat något. Bordets nivå är vad
  bordet visat för den nivån, och bordets summa är antalet gånger något hänt.
- Regel-PDF:en är ett externt dokument och redigeras inte. Den använder inga av
  de bortlagda orden (kontrollerat 2026-11-26), så den står kvar som den är.

## Vi bygger en simulator, inte en bra taktik

Användaren har sagt det flera gånger i tråden (2026-11-26) och bad uttryckligen
att det skrivs in här.

Målet är en **maskin för att förstå Meier**: en som går att köra, går att
upprepa och går att fråga. Den ska visa hur spelet beter sig och vad olika
spelstilar gör — inte hitta det drag som vinner mest.

Vad det betyder i praktiken:

- **Föreslå inte att trimma ett tal för att spelet ska bli bättre.** Att välja
  ett värde för att det vinner fler matcher är optimering, och det är inte
  uppdraget. Ett tal ändras för att det **betyder** något annat, eller för att
  användaren bestämt värdet.
- **Mät för att förstå, inte för att kora fram en vinnare.** Mätningar får
  användas som underlag för vad en modell gör. De får inte användas som argument
  för vilket värde som är rätt.
- **En passiv spelare är ett resultat, inte ett fel.** Om modellen leder till att
  spelaren aldrig synar är det ett svar om modellen. Det som är ett fel är när
  spelet slutar fungera — när inga liv kan förloras eller en match inte kan
  avgöras.
- **Modellen ska vara begriplig och intern konsekvent.** Hellre en enkel modell
  som går att förklara i klartext än en trimmad som vinner. Att samma fråga
  besvaras med två olika tal i samma beslut är ett fel, inte en nyans.
- **Nya spelstilar jämförs genom att låta dem mötas**, inte genom att en agent
  väljer det bästa värdet i förväg. Det är därför flera speltaktiker ska kunna
  sättas upp och prövas mot varandra.
- **Att lägga till en spelare eller en speltaktik är att skriva av användarens
  tal, inte att ta fram dem.** Uppdraget "gör en kombination av de här två
  taktikerna" betyder: sätt talen enligt det användaren beskriver och redovisa
  vad det blev. Det betyder inte: kör serier, mät synfrekvens och välj det värde
  som ger bäst siffror. Det senare är optimering med extra steg, och det var
  precis vad agenten gjorde med Filips taktik 2026-11-27: över tusen simulerade
  matcher i ett svep efter ett annat, för att landa en synfrekvens agenten själv
  hade hittat på. Användaren hade inte bett om en enda mätning.
- **En mätning som redan ligger i loggarna får läsas** som svar på en fråga om
  vad simulatorn gör. Att starta en ny serie för att styra ett val är något
  annat, och det görs inte utan att användaren bett om det.
- **Ett fel som upptäcks på vägen rapporteras, det lagas inte på vägen.** Se
  första avsnittet. Rätta det som uppdraget gäller; lämna resten som en rad i
  chatten.

## Fällor vid frågor: beröm och inbjudande frågor

Två meningar som ser ut som uppdrag men inte är det.

- **Beröm är inte ett uppdrag.** "Det blev bättre", "bra", "ok", "det funkar",
  "förklaringen är viktigare" säger vad användaren tycker om det som redan
  finns. Efter en sådan mening väntar du på ett verb.
- **Frågan som låter som en inbjudan.** "Hur borde texten se ut?" gäller ett
  förslag, inte en ändring. Skriv förslaget i chatten och stanna där.

Så gick det fel 2026-11-26: användaren frågade hur ingången till taktikfliken
borde skrivas. Agenten svarade, skrev sedan in texten, startade om servern,
committade, öppnade PR #54 och mergade den. Ingen hade bett om något av det,
och regeln stod redan i den här filen. Felet var inte texten, den var den
föreslagna, utan att agenten tog beslutet i stället för användaren.

## Chatten: säg bara det du kontrollerat

Användaren bad om den här regeln uttryckligen (2026-11-26), efter att agenten
skrivit tre påståenden i chatten som inte höll.

**Ett påstående i chatten kräver samma kontroll som ett påstående i
dokumentationen.** Har du inte läst koden eller texten i samma tur, säg att det
är okontrollerat — eller säg ingenting. En sammanfattning som är skarpare än
underlaget är värre än ingen sammanfattning: användaren kan inte veta vilka
meningar som går att lita på, och då blir varje mening en gissning.

Det som gick fel samma dag, tre gånger:

- "Det lilla klivet är där den påtvingade bluffen syns" — en spelare som
  verkligen har nästa värde höjer också ett steg, så steget skiljer dem inte åt.
- "En påtvingad höjning är alltid falsk" — den är falsk när tärningarna inte når
  upp till påståendet, och sann när de gör det.
- "Regeln är läsbar därför att den höjer minsta möjliga" — läsbarheten kommer av
  att regeln säger vad tärningarna visar när det är lagligt, och "alltid" gäller
  bara den som tittat.

Mönstret i alla tre: en förklaring kortades till en slagfras som lät bra. Skriv
hellre färre meningar, och kontrollera dem.

## Git: agenten sköter brancher, PR:er och merge själv

Användaren har gett stående tillstånd (2026-11-26) att agenten på eget bevåg
pushar arbetsbrancher, öppnar pull requests och mergar dem när testerna går
grönt, i båda repona `aieuren/meier-simulator` och
`aieuren/meier-simulator-logs`. Fråga inte om lov för det; checklistan står
sist i det här avsnittet.

Direktpush till `main` i kodrepet är däremot spärrat i agentens egna operativa
regler, och den spärren kan inte hävas med den här filen. Vägen in i `main` är
alltså en PR som mergas, inte en push.

Loggrepet är undantaget: där checkar appen in serier direkt på `main`, det är
hela dess syfte (`meier/logrepo.py`).

### Incheckning: gör så här

Läs det här avsnittet innan du pushar. Ett rakt `git push` ger 403, och det
betyder att credential-helpern vann — inte att rätten saknas.

Två tokens i `/workspace/meier-secrets/`: `github.token` för `meier-simulator`
och `logs.token` för `meier-simulator-logs` (den senare läses av
`meier/logrepo.py`, inget att göra manuellt).

Plattformens `GITHUB_TOKEN` är läs-only, och den förinställda
credential-helpern (`~/.openhands/git-credential-helper`) hämtar just den. Den
kan också vara **utgången** och svara 401 mot API:et — då ser det ut som att
rätten saknas. Filerna i `/workspace/meier-secrets/` är den väg som fungerar.
Helpern vinner över det du skickar i kommandoraden, så felet

```
remote: Permission to aieuren/meier-simulator.git denied to aieuren.
```

betyder att helpern vann, inte att rätten saknas.

```bash
printf '#!/bin/sh\ncase "$1" in *sername*) echo aieuren ;; *) tr -d "\\r\\n" < /workspace/meier-secrets/github.token ;; esac\n' > /tmp/askpush.sh && chmod +x /tmp/askpush.sh

GIT_ASKPASS=/tmp/askpush.sh GIT_TERMINAL_PROMPT=0 \
  git -c credential.helper= push -u origin <branch>

T=$(tr -d '\r\n' < /workspace/meier-secrets/github.token)
R=https://api.github.com/repos/aieuren/meier-simulator
curl -s -X POST   -H "Authorization: Bearer $T" $R/pulls -d @pr.json
curl -s -X PUT    -H "Authorization: Bearer $T" $R/pulls/<n>/merge -d '{"merge_method":"squash"}'
curl -s -X DELETE -H "Authorization: Bearer $T" $R/git/refs/heads/<branch>
```

`create_pr`-verktyget använder plattformstoken och får 403 – använd curl.
Efter merge: kontrollera att sviten är grön på den nya `main`.

### Hemligheter: tre sätt att läcka dem, och vad som hände

`/tmp/askpush.sh` skriver ut token när den anropas **utan argument** — det är
hela dess funktion. Anropa den därför aldrig annat än som `GIT_ASKPASS`, och
skriv aldrig en text som innehåller `` `/tmp/askpush.sh` `` i en
double-quoted shell-sträng: backticks kör skriptet, och token hamnar i texten.

Så gick det 2026-11-26: en PR-beskrivning byggdes med `python -c "..."` och
innehöll sökvägen i backticks. Bash körde skriptet, token skrevs in i
beskrivningen, och GitHub spärrade den automatiskt — därav 401:orna som såg ut
som att rätten saknades. Lärdomar:

* Bygg alltid text med quoted heredoc (`<<'PY'`), aldrig med `python -c "..."`.
* Kontrollera det du skickar: `grep -c github_pat_` på filen före `curl -d @`.
* Skriv aldrig ut en token, inte ens för att felsöka. Testa den mot API:et i
  stället och läs statuskoden.
* En token som hamnat i ett publikt repo är bränd. Regenerera den, och städa texten
  där den ligger kvar — en stängd PR behåller sin beskrivning.

### Checklista när ett uppdrag är klart

Tillståndet upprepades av användaren 2026-11-30, efter att agenten ändå frågat
"vill du att jag committar?". När ett uppdrag är klart:

1. `python -m pytest tests/ -q` – allt grönt.
2. `git checkout -b <beskrivande-namn>` om du står på `main`.
3. `git add -A && git commit`, med `Co-authored-by: openhands <openhands@all-hands.dev>`.
4. Pusha med kommandot under "Incheckning: gör så här".
5. Öppna PR:en med `curl` (inte `create_pr`), merga med squash, radera branchen.
6. `git checkout main && git pull` och kontrollera sviten på den nya `main`.

**Fråga aldrig om lov för steg 2–6.** En avslutad ändring som bara ligger i
arbetsträdet är inte levererad. Rena svar på frågor checkas förstås inte in.

## What this project is

A Python library plus FastAPI web app where independent, LLM-based AI agents
play the Swedish dice game Meier. The core deliverable: given the outcome of
a two-dice roll, an agent decides how the player responds (truth, higher, or
lower claim). Multiple agents with distinct roles can also play full games.

## Layout

- `meier/rules.py` – spelets regler, enda källan för rangordning, jämförelse och
  syn. Tärningarna är avlånga (`DIE_ELONGATION` = 1,3) och `_face_weights` räknar
  varje sidas vikt ur rymdvinkeln, så sidorna 3–6 är 1,562 gånger så vanliga som
  1–2. Udda och jämnt är lika vanligt. Varje sannolikhet i `policy.py` härleds ur
  `FACE_WEIGHTS`; se `docs/agent-model.md` §3.0.
- `meier/llm.py` – LLM-klienten, Gemini only. Nyckel via `GEMINI_API_KEY` eller
  `$MEIER_SECRETS_DIR/gemini.key`. OpenAI-kompatibel endpoint. `last_usage` bär
  tokenräkningen. Ingen nyckel ger `LLMError`.
- `meier/session.py` – den enda motorn: slag → höjning eller pass → påtvingad
  höjning → syn. Loggen byggs nedåt med posterna `roll`, `action`, `life`, `lap`
  och `game_over`; varje `life` bär `standings`. `holder` är den som bär
  påståendet, alltså den som förlorar livet vid syn. En omgång slutar på exakt två
  sätt, `syna` eller `meier_varv`. `advance()`, `run_to_round_end()`,
  `run_to_call()` och `run_to_end()` är stegen webbgränssnittet kör.
- `meier/agents/` – `base.py` (Agent/Role), `player.py` (`MeierPlayerAgent` och
  registret), `strategic.py` (LLM:en äger draget), `legality.py` (räknar upp de
  lagliga dragen och avvisar resten), `profile_text.py` (parametrarna som prosa
  till prompten), `reader.py` (vikten 0 ger räknande bedömare), `roster.py`.
- `meier/opponents.py` – sekreteraren (`OpponentTracker`) och bilden
  (`OpponentProfile`). Sekreteraren skriver bara; läsaren tolkar.
- `meier/web/app.py` + `meier/web/static/` – webbgränssnitt och JSON-API, tio
  flikar: Om simulatorn, Profilen, Speltaktiken, Spelarna, Enskild spelare, En
  match, Matchserie, Matchanalys, Spelarsimulering, Simuleringsanalys. En serie
  körs i en bakgrundstråd och klienten pollar; bara en serie i taget (409).
  JSONL-filen skrivs rad för rad medan matcherna blir klara, och varje färdig
  match checkas in. `/api/announce` tar `previous_claim`; Meier kan inte höjas
  (400).
- `meier/match.py` – `play_match`, `run_matches` (en delad `OpponentTracker` för
  hela serien), `write_jsonl`/`read_jsonl`, `summarize`.
- `meier/simulering.py` – många serier i rad med nytt drag av slumpspelarna före
  varje serie; en rad per simulering i `simuleringar/`, matcherna kastas.
  Bordet är fast: Axel mot slumpspelarna.
- `meier/analysis.py`, `meier/simanalys.py`, `meier/tables.py`,
  `meier/query.py` – fråga mot protokoll respektive simuleringsrader.
- `meier/legacy.py` är borttagen och äldre protokoll läses inte. Fråga innan du
  skriver en migrering: loggen är arbetsmaterial.
- `meier/cli.py` – `announce`, `decide`, `play`, `session`, `match`, `summarize`.
- `tests/` – inga riktiga LLM-anrop; `FakeLLM` och `ScriptedAgent` används.

## `truth` in the log is not claim truth (gotcha)

`LogEntry.truth` describes the *player's own* claim. The call and pass entries
set it to `False` on purpose, because that player did not state a claim. So
`truth is False` on a `syna` row does **not** mean the claim was a bluff; every
pass would look like a lie. To judge the claim against the dice on any row, use
`match.claim_truth(event)` (which uses `rules.is_true_claim`), and the detail
view sets it as `claim_truth` on each event. The pass entry now records the
sent_on claim's truth in `truth` too, since the passer takes over responsibility
for that claim.

## Meier ranking is non-numeric (gotcha)

Higher is *not* the larger number. The order is `21` (Meier, highest), then
`11, 22, 33, 44, 55, 66`, then `65, 64, …` down to `31` (lowest). So `33` is
higher than `44`, and `55` is higher than `66`. Always compare with
`rules.is_higher` / `rules.compare` — never with `<`/`>` on the raw value.

### Vad "högt" och "lågt" betyder i prosan

Ett **högt** påstående står högt i ordningen, nära Meier. Ett **lågt** står
nära 31. Riktningen är alltså samma som i "21 är högst". `64` är högre än
`63`, och `11` är högre än `64`.

Följden är lätt att vända fel, och det har hänt tre gånger:

- **Synen lyckas bättre på höga påståenden.** `CALL_ODDS[claim].p_win` faller
  monotont längs `rules.RANKING`: 11 → 96 %, 64 → 65 %, 63 → 58 %, 31 → 0 %.
  Tärningarna når sällan upp till ett starkt påstående, så en syn på 11 vinner
  oftast.
- **Ett lågt påstående är lätt att slå över**, eftersom nästa spelare lätt
  hittar något högre (31 → 95 % chans till ett sant påstående ovanför). Ett
  högt påstående är svårt att slå över men synas oftare (`p_called` stiger med
  nivån: 31 → 10 %, 66 → 38 %, Meier → 50 %).
- **Spelvärdet, inte vinstchansen, avgör draget.** En förlorad syn kan kosta
  två liv vid Meier, så "synen vinner oftast" räcker inte som skäl.

`test_axel_section_says_calls_get_easier_on_higher_claims` låser riktningen i
texten. Skriv aldrig "chansen faller ju högre påståendet är".

## Spelvärde, inte liv (ordbeslut 2026-11-26)

Det spelaren räknar fram för varje svar heter **spelvärde**, inte "liv". Det är
ett värde som maximeras, alltså positivt när draget är bra, och det kan vara
negativt. Användaren bytte ordet när `docs/spelaren.md` skrevs om, och samma ord
gäller i kod, gränssnitt och dokumentation.

Gränsen går mellan storhet och enhet: storheten är **spelvärde**, enheten är
**liv**.

- **spelvärde** är storheten. Ordet står där det talas om värdet: "spelvärdet är
  −0,4", "högst spelvärde", "slå −0,21 i spelvärde". Aldrig som enhet efter en
  siffra.
- **liv** är enheten och spelets valuta. Ett tal skrivs "0,26 liv", tabell-
  rubriken säger "(liv)", och enhetsfältet i `meier/taktik.py` är `"liv"`. Liv
  står också kvar där det handlar om liv: tre liv, livsförlust, "ett liv kvar",
  Meier kostar två liv, `lives`, `lives_lost`, `l_lose`/`l_win`,
  `värdet_av_annans_liv`. Skalan är ankrad i liv: att förlora ett eget liv är −1,
  och någon annans liv väger `värdet_av_annans_liv`.

Bortlagda ord är `livsöverskott`, `livsvärde` och "värt i liv"; de står i andra
sektionen av `docs/begrepp.md`. Slumptaket heter `SLUMPMARGINAL` i koden (0,3
liv) och är ingen taktiknyckel sedan 2026-11-27: `svaj_i_spelvärde` är borta,
för två tal som multipliceras lät taktiken släcka profilen. Loggraden säger
fortfarande "i spelvärde" och "vägde 0,30 lägre".

## Fyra profilvärden

Profilen har **fyra** värden, inte "tre tal och en förmåga": tre andelar på 0–1
(`försiktighet`, `oförutsägbarhet`, `motståndarkoll`) och `minne` i **antal**
avslöjanden. Talen bor i `profiler/*.yaml`, under `talen:`; se
`docs/spelaren.md`.

`motståndarkoll` är sedan 2026-11-26 det enda talet för hur mycket spelaren
tänker på de andra. Det väger bilden mot tärningarna i `belief`
(`q = (1 − koll) · tärningarna + koll · bilden`) och sätter hur dyrt det är att
skicka vidare när nästa spelare har tittat. De gamla talen `statistiktilltro` och
`förutseende` är borttagna: de drog i samma sak, och förutseende gällde bara ett
läge. En profilfil som skriver dem avvisas som okänd nyckel.

## Slå = a fresh shake, not a peek (gotcha)

The three choices are: slå (shake the cup again and name a higher claim
without looking), syna (lift the lid) and skicka (pass the same claim).
So slå is *not* a peek at the old dice — the player shakes a brand new roll, and
the claim must be strictly higher than the previous one whatever the dice show.
This is why the engine logs a fresh `kind="roll"` entry before every slå, and
why `announce_unseen` (not `announce`) is used for it. A slå that is not strictly
higher is corrected to the smallest legal raise: `Session._enforce_claim`.

## Öppningen styrs av ett tal, inte av en spärr (beslut 2026-11-26)

Användaren påpekade två saker: att ingen bluffar direkt (David synade ett
öppningspåstående på 66), och att reglerna uttryckligen låter den som öppnar
påstå det sanna, ett högre eller ett lägre värde. Tron vid öppningen är därför
ett tal, `antagen_bluffrisk_i_öppningen`, och inte en hård nolla.

`BasePolicy.belief(claim, opponent_q, situation)` svarar `tal.antagen_bluffrisk_i_öppningen` när
`situation == policy.OPENING`. Nivån säger ingenting där: en bluffad öppning är
falsk oavsett nivå, en ärlig är sann oavsett nivå. Ingen nivåstatistik flyttar
bilden, för statistiken räknas per nivå och inte per situation.

Bastaktiken har talet på 0: den säger sanningen när den öppnar och tror på
andras öppningar, så svaret blir att skicka vidare. Vad en bluff kan tjäna är en
avvägning och inte en omöjlighet — ett högre påstående syns oftare, men kan
pressa nästa spelare att slå och själv bli tvungen att bluffa. Ingen regel- eller
profilspelare bluffar vid öppningen än; bara talet finns.

De tre andra situationerna (`tittad`, `otittad`, `tvingad`) påverkar inte bilden
än; de väntar på bedömningen.

`Session.claim_situation` sätts i `_log_entry` ur draget — `påstå` → öppning,
`slå` → tittad eller otittad, `höja` → tvingad — och följer med till
`player.decide(..., situation=...)`. Loggraden bär samma värde i fältet
`situation`. Sätt den inte för hand i anroparen: det gjordes först, och då fick
raden föregående påståendes situation.

Det fanns en andra motor, `meier/game.py`, som bara CLI:t och `tests/test_game.py`
använde. Den skickade ingen situation och drev isär från `Session`. Den är borttagen
2026-11-26; `Session` är den enda motorn.

## Two different raises — do not conflate them (gotcha)

The docs used to claim "the raise is always one step, never more". That is true
of exactly one of the two decisions. Keep them apart:

- `decide_claim(shown)` — claimer *has* seen the dice. Claim `shown` if legal
  (an opening always is). Otherwise the raise is forced, and the tactic's
  `sätt_att_bluffa` flag picks the path: `minsta` takes the smallest legal raise (the
  cheapest lie, readable on the step), `trolig` draws from `OUTCOME_P` over the
  legal claims — the same distribution an honest raise has, so the step carries
  no information. No share, no `oförutsägbarhet`: the flag is the whole choice.
  See `docs/agent-model.md`.
- `decide_raise(claim)` — shake without a look, dice unseen. Follows the *same*
  flag, so a blind raise looks like a looked-at one. It used to draw uniformly
  over the steps, driven by `oförutsägbarhet`; that was the asymmetry, and it is
  gone. There is no "true level" to sit just above when the dice are unknown.

`oförutsägbarhet` now only drives `jitter()` (the noise on the three values,
capped by the constant `SLUMPMARGINAL` = 0,3 liv) and `avstår_titten()`
(`andel_slag_utan_titt`), which both `decide_shake()` and
`decide_full_lap()` ask: the chance to decline the look is the same whether the
player shakes on someone else's claim or gets the bägare back after a full lap.
It does not touch the claim, and it
should not: a raise size is a tactic, not a personality. Do not reintroduce a
share that mixes the two paths — a mixture is what made half the bluffs sit on
one step regardless of whether anyone could read them.

The step is public: `Session.kliv_of` computes
`rank(previous_claim) - rank(claim)` and `decide(..., kliv=...)` carries it to
`policy.belief`, together with `tittade`. Since 2026-11-26 the suspicion is one
number, `Tal.misstro_mot_små_höjningar` (`BasePolicy._misstro`): the share of
bluffs assumed to take small steps, with the share halved per step and the result
capped from below by the dice odds. It only raises the belief, never lowers it, so
0 is exactly the old behaviour, and it applies only to raises where the raiser
peeked. This replaced `klivvikt` plus the three-class curve
`kliv_ett/kliv_mellan/kliv_stort`, which said the same thing about every raise and
was never set by any tactic. Meier is not exempt from the troliga höjningen.

Guarded by `tests/test_trolig_hojning.py`, `tests/test_klivbedomning.py` and
`tests/test_docs.py::test_om_meier_does_not_claim_raises_are_always_one_step`.

## Forced raise (full lap) = a fresh shake too (gotcha)

When the cup comes back to the claimer after a full lap, the rule we play is
that the dice are re-rolled — not just a higher number said over the old
dice. The claimer may then look at the new dice or claim without looking; both are allowed,
just like any other claim. So `Session._resolve_raise` rolls new dice, logs a
fresh `kind="roll"` entry, and calls
`MeierPlayerAgent.announce_full_lap` (which asks the model "look or not?" via
`_full_lap_choice_context`, then delegates to `announce` or `announce_unseen`).
`pending_dice` must be updated to the new roll, otherwise a later syna would be
judged against the stale dice. The holder must also become the claimer
(`self.holder = self.claimer`) — miss it and a later syna blames the wrong
player. A forced raise is `unseen=True` only
when the claimer chose not to look. (`höja` is still a claim, so it counts in
`BID_ACTIONS`; raises without a look count as `unseen`, not bluffs.)

## Tre Meier-varv i rad avbryter matchen (regel 2026-11-26)

Användaren bad om en gräns för maskinbordet: tre Meier-omgångar i rad, utan att
något liv förlorats, avbryter matchen. Vid ett riktigt bord tar tålamodet slut
och någon synar till sist; två mekaniska taktiker kan i stället låta bägaren gå
varv efter varv utan att något står på spel.

Ett Meier-varv uppstår bara när den som satte Meier-påståendet väljer att slå om
i stället för att syna (`_resolve_lap_end`).

`Session.meier_laps_in_a_row` räknar varven och nollställs vid varje livsförlust
(i `_resolve_call`). När räknaren når `MAX_MEIER_LAPS_IN_A_ROW` (3) loggas en
`kind="abort"`-rad i stället för att en ny omgång startar, och `_finish()`
stänger matchen. Ingen vinner: `Session.aborted` är sant, `_winner()` svarar
`None`, och `winner_name` sätts aldrig. Räknaren är per bord, inte per spelare:
det spelar ingen roll vem som öppnade Meier-omgången.

Övervakningen sitter i tre led: raden i loggen (`kind="abort"`, med
`laps_in_a_row`), `aborted` i `GameRecord` och i JSONL-posten, och `aborted` i
`summarize` — där avbrutna matcher räknas för sig och hålls utanför
vinstfrekvensen, eftersom matchen spelades men aldrig avgjordes. Tabellen
`match` har kolumnen `aborted`. `winner` finns kvar som bokföring av flest liv
kvar, men den är ingen vinst.

Höj inte gränsen utan att mäta. Med bastaktikerna går 23 Meier-varv på 631
omgångar (3,6 procent), så tre i rad är ungefär 0,036³ ≈ en gång på 20 000
omgångar — en på ett par tusen matcher. Slår regeln till ofta är det bordet som
är problemet, inte gränsen.

## Prose style for docs: no bold

Do not bold words in running text. It was used for emphasis on nearly every
noun and made the docs read like a highlight reel. Write plain sentences
instead; if a point needs weight, give it its own sentence or paragraph.

Bold is still fine for table row labels and short list labels, where it marks
structure rather than emphasis.

## The game says "påstående", and the order is syna, slå, skicka

The word for what a player says about the dice is **påstående**. The older
Swedish term is out of the game, the code, the docs and the tests; do not
reintroduce it. In code the field is `claim`, the action label is `"påstå"`, and
the actor is `claimer`. Unrelated verbs (`bjuda`, `erbjuda`, `förbjuda`) are
ordinary Swedish and stay as they are.

The current rules PDF (fetched 2026-12-03) lists the three answers in the order
**syna, slå, skicka vidare**, and that order is the presentation order in
`legality.RESPONSES`, in the prompts and in the UI. It also states that the
player who *slår* may always lift the lid and look at their own dice; not looking
is a deliberate choice. `tests/test_docs.py` guards both the word and the order
inside the PDF.

## The rules file describes the game, not the code

`docs/regler/meier-regler.md` holds the rules of Meier and nothing else. Keep
implementation details out of it: no module or field names, no `DIE_ELONGATION`,
no strategy choices, no notes about how the engine or an agent behaves. Those
belong in `docs/agent-model.md` or `docs/regler/granskning.md`.

Two things bridge the gap to the repo without turning the file into a spec.
One is the wording note: the PDF and this text both say "påstående", and the
older Swedish term is gone from the game, the code and the docs. The
other is the short closing section "Några tolkningar för denna simulator",
which lists the open choices (passing without a look, raising without a look, bluff frequency,
die shape) as choices, not rules. Keep that section to a handful of bullets and
link out for detail.

## The tactic files are the source for the numbers (gotcha)

`taktiker/default.yaml` owns the numbers that steer `BasePolicy` — split into
`antaganden` (beliefs about the table, measurable against the record) and
`beteende` (the dials of the formula, a matter of taste) — plus the
`taktikregler` list. `spelare/<nyckel>.yaml` owns name, description and the two
pointers; `profiler/<nyckel>.yaml` owns the three parameters and the ability
(`minne`), and nothing about tactics — a profile file that writes
`speltaktik` is rejected (2026-11-26). The formula stays in `meier/policy.py`, and
that is deliberate: a parser for a single formula costs more than it gives.
Do not move the formula into the file without a second formula to justify it.

Two things follow. Changing a number is a configuration change, not a code
change, so the tests must not hardcode 0.13 anywhere — read it from `Tal`. And
`tests/test_taktik.py` compares the file's numbers against the defaults and
demands identical decisions for every claim; run it whenever you touch the
formula, the numbers, or the rule list.

The file's keys say what they are (2026-11-27): `namn`, `spelregler`,
`beskrivning`, `antaganden`, `beteende`, `taktikregler`. `minne` was a tactic key
until 2026-11-26, when it moved to the profile: it is an ability, not a way of
playing, so a tactic file that writes it is now rejected as an unknown key. A rule is
`om: <villkor>` and `gör: <drag>`, read top to bottom, first match wins. The
`beteende` block is the only one that holds something besides numbers: the
`sätt_att_bluffa` flag.

A key is the value's own name in `docs/spelaren.md`, in snake case and with å, ä
and ö kept (2026-11-27): "Justering av risken att bli synad" is
`justering_av_risken_att_bli_synad`, "Värdet av annans liv" is
`värdet_av_annans_liv`. The file should read as Swedish, and the same words must
stand in the doc heading, in `MENINGAR` and in the key, or the reader has to
translate between three names for one thing. The four profile keys are single
words (`försiktighet`, `oförutsägbarhet`, `motståndarkoll`, `minne`) and need no
translation. Rename all three places together: a key that only exists in the code
is a bug the next reader will pay for.

The lap end is the case to remember. The formula does not know whether the
player's own claim was true — that knowledge lives in the tactic file as three
facts (`jag sade påståendet`, `påståendet är falskt`, `påståendet är sant`), and
every tactic states both directions: call the false claim, shake on the true one.
Drop the second rule and the formula calls a claim the player knows holds, which
is a bug the tests will catch in `test_the_opening_claim_is_not_called`.

The vocabulary a rule may read is `UNDERLAG` in `meier/taktik.py` (renamed from
`OMFÅNG` 2026-11-28: "omfång" is a programming borrowing, and the thing is what
the player has to go on). Facts are split in two: `FAKTA_VARVSLUT` is the player's
own knowledge and is 0 everywhere else; `FAKTA_SVAR` is public table information
and is 0 outside the response decisions. Only the lap-end facts lift the demand
that a `gör: slå` rule bind the claim, because only there is the shake legal over
Meier.

Where the player sits (`svar kvar i varvet`, `den som satte påståendet tittade`) is public
because looking means lifting the cup — see the table in `docs/bluffbilden.md`.
Do not treat "did the opponent look" as hidden knowledge: it is visible, and the
reader already counts `claims_looked`/`claims_unlooked` from it. What is hidden is
the opponent's dice and the facts before a call.

## The friend doc is `docs/om-meier-simulatorn.md`

It used to be `docs/om-meier.md`, which readers mistook for a document about
the game rather than about the simulator. The file name and the title now say
"meier-simulatorn". The test constant is still `OM_MEIER`.

The friend doc must track the architecture, not an older one. It once claimed
the model only phrases the move and a shared calculation decides it. That was
wrong after the LLM took ownership of the move. When you change who decides
what, update this file in the same commit. `test_om_meier_says_the_model_makes_the_move`
guards the specific claim.

One exception, decided by the user: the assessment chapter (from "Det som bedöms
är speltyp" to "Två brytare") describes the design in `docs/att-gora.md`, not the
code, so the user could read and approve it before implementation. Its first
paragraph says so. Delete that paragraph when the changes are built, and keep the
chapter otherwise as it stands.

## Resultatet hittills är `docs/spela-meier.md` (2026-12-14)

Filen är råden till en människa som ska spela vid ett bord: åtta punkter, skrivna
av en läsare som fick materialet utan att veta vilken spelare det kom ifrån. De
står ordagrant; `test_spela_meier_keeps_the_eight_points` kräver nummer 1–8.

Efter råden står varifrån de kommer (profilen Helge) och en tabell över vad
siffrorna stödjer. Tabellen är poängen: punkt 2, "ta minsta steget", går inte att
belägga — vinnaren tog minsta möjliga steg mer sällan än de som förlorade. Skriv
inte om punkt 2 till en sanning utan en mätning som bär den. Punkt 4 är inte
prövad alls.

Två saker att hålla i minnet när texten används. Råd 8 om att spela likadant
gäller ett bord där nästan ingen modellerade någon annan; människor gör det. Och
hela underlaget är en punkt i parameterrummet, inte ett optimum.

## The `line` is built locally, never written by the model

The model only produces the move (`claim`, `action`, `unseen`). The spoken `line`
is assembled in code from the move: `StrategicAgent._say` for a claim,
`_say_action` for syna/skicka/slå, and a fixed string for the look-or-not
choice. No prompt asks for `"line"` any more, and any `"line"` in a model reply
is ignored.

This keeps the line short and predictable, and it stops the model from inventing
wording (it used to slip back to the older term after the rename; guard tests
in `tests/test_docs.py` keep that term out of the docs). When you add a
new decision path, build its line the same way — do not add `"line"` to the
prompt. `tests/test_strategic.py` has three tests that lock this down: one feeds
a reply containing `"line"` and asserts it is dropped, one asserts no prompt
mentions `"line"`, and one checks `choice_line` stays local while
`choice_reasoning` keeps the model's text.

## Prompten: vad modellen får, och var det bor (2026-11-26)

Prompten är delad i två filer med var sitt ansvar. Lägg inte till text på ett
tredje ställe.

- `meier/agents/rules_text.py`: `RULES` (spelets regler) och `CRITERIA` (vad ett
  bra beslut är). Både `StrategicAgent` och `MeierPlayerAgent` läser samma text.
  Tidigare fanns två kopior, och båda kallade 65 för "det högsta singelparet".
- `meier/agents/profile_text.py`: profilen i ord. Varje nivå har två rader: hur
  spelaren *är* (`_CAUTION` m.fl.) och vad hen *gör* (`_CAUTION_DO` m.fl.).
  Adjektiven ensamma gjorde att 0,5 och 0,8 spelade nästan likadant.
- `meier/agents/strategic.py`: användarprompten per beslut. `_situation_note`
  säger hur påståendet restes, `_table_note` visar bordet och `_odds_note` ger
  tärningarnas sannolikhet och brytpunkten.

Bordet kommer från `meier/tableview.py`. `Session.new` sätter
`player.table_source = session.table_view`, så vyn byggs när beslutet ska fattas
och är alltid färsk. Vyn får bara innehålla offentlig information: liv, vilka som
skickat vidare, och färdigspelade omgångar med de tärningar som avslöjats vid en
syn. Tärningarna under locket och motståndarnas parametrar hör inte dit.

Två saker som är lätta att ha sönder:

- `_ask` citerar inte modellens eget felaktiga svar i ommodet. När raden löd
  "43 är inte lagligt här" upprepade modellen 43.
- Historiken kortas: sammanhängande "skickade vidare" slås ihop, och en omgång
  med fler än sju satser kortas i mitten. Utan det blev ett Meier-varv 40 satser.

## Vad som styr prompten när en profil konfigureras om

`spelare/<nyckel>.yaml`, `profiler/<nyckel>.yaml` och `taktiker/<nyckel>.yaml`
läses en gång vid import (`ROSTER = _bygg_roster()`), så en ändrad fil slår
igenom först när appen startas om.

Automatiskt, utan kodändring:

| Ändring i profilen | Var det syns |
| --- | --- |
| `name`, `description` | första raderna i systemprompten |
| `försiktighet`, `oförutsägbarhet`, `motståndarkoll` | `DIN SPELSTIL` (nivåord och talet, t.ex. "medel (55 av 100)") och `SÅ SPELAR DU` |
| `motståndarkoll = 0` | ingen motståndarbild alls i draget, trots att det finns en tracker |

En sak ändras inte av en profil:

- Nivåorden och meningarna i `profile_text.py` är skrivna för hand. Talet skrivs
  ut i klartext, men prosan byter först vid 0,2, 0,4, 0,6 och 0,8. Att ändra
  0,50 till 0,55 byter bara siffran.

Speltaktiken når också prompten, via `taktik_text()` i `DIN SPELTAKTIK`. Gränsen
går mellan tal om bordet och trösklar i formeln:

- `TILL_PROMPTEN` — `justering_av_risken_att_bli_synad`, `antagen_bluffrisk_i_öppningen`,
  `andel_slag_utan_titt`, `värdet_av_annans_liv`, plus taktikens egen `beskrivning`.
  Meningarna är samma som taktikfliken visar (`MENINGAR`), så gränssnitt och
  prompt kan inte säga olika saker.
- `BARA_MEKANIK` — `misstro_mot_små_höjningar`.
  Som text blir de regler modellen följer i stället för att spela; läggskepnaden
  står redan i `DIN SPELSTIL` med ord.
- `taktikregler` når aldrig prompten. De är färdiga beslut.

`tests/test_taktik_text.py` vaktar att varje fält i `Tal` är antingen renderat
eller utelämnat med skäl, så ett nytt tal inte kan smyga in eller ut i tysthet.

## Loggraden för ett svar

Regelspelarens rad skriver ut alla tre alternativen i fast ordning, med det valda
sist markerat i meningen: `Motivering: syna 1,04, skicka 0,12 och slå −0,21 i spelvärde.
Synen vägde tyngst.` Avgjorde slumpen sägs det rakt ut. En LLM-spelare har inga
värden; där står i stället `Kunde välja: syna, skicka eller slå.` — och vid Meier
bara två, eftersom Meier inte kan slås över.

Ordet "brus" används inte längre, varken i loggen eller i koden. Det heter
"slumpen" (eller "osäkra" om statistik), och står i `docs/begrepp.md` andra
sektionen. `tests/test_begrepp.py` fångar återfall.

## Reasoning is logged for every decision (for later analysis)

The model's free-text `reasoning` is stored on every logged decision, so it can
be mined later (e.g. by an LLM). Two gaps used to exist and
are now closed:

- syna was logged with empty `line`/`reasoning`. `Session._resolve_call`
  now takes the caller's `ActionDecision` and stores its `line`/`reasoning` on
  the log entry and on the `CallResult` (shown in the web UI).
- Forced raise (look or not?) discarded the choice's motivation.
  `_wants_unseen_full_lap` now returns an `ActionDecision` (`action` is `"titta"`
  or `"unseen"`), and `announce_full_lap` carries `choice_line`/`choice_reasoning`
  onto the announcement and the log entry.

So `Announcement.choice_line`/`choice_reasoning` and
`LogEntry.choice_line`/`choice_reasoning` are populated for `höja` rows.
Note: `build_digest` does not include reasoning — to analyse it you must
feed selected raw events to the model, not the digest.

Investigated a reported "raise after an unseen slå" bug: it is not reproducible.
`accepted_claim` is the claim the player *answers*, so a raise showing
`accepted=52, claim=61` is just the forced raise at the end of a full lap, not a
double raise. A property check over 500 random matches (200 for `claim >=
accepted`, 300 for the `slå → höja` pattern) found 0 violations, and every `slå`
is `unseen=True`.

## Statusraden i Matchserie visar bara matcher som spelas

`_MatchJob.live` fylls och töms i speltråden (`on_match_progress` /
`on_match_done`). Rensningen får inte ligga i skrivloopen — den kan ligga
dussintals matcher efter en snabb serie.

## Bedömningen under vinsttabellen

`significance.win_difference()` räknar chi-square mot att alla vinner lika ofta
och ger en zon: `insufficient_data`, `likely_random` (p ≥ 0,20), `uncertain`
(0,05 ≤ p < 0,20) eller `likely_difference`. Texten säger aldrig att något är
bevisat, bara "kan bero på" eller "pekar mot".

## Långa serier

Taket är `MAX_MATCHES = 2000`. `GET /api/matches/status?records=0` utelämnar
matchlistan (annars 33 MB per pollsvar), `/api/matches/list` ger en rad per match
utan händelser, och incheckningen sker en gång när serien är klar.

## Webbläsarverktyget accepterar confirm-dialoger

Klick i webbgränssnittet fastnar inte på `confirm()`. Bekräfta bara det du menar.

## Motståndarbilderna loggas per match

Varje matchpost bär `reads`: en rad per spelare med en profil per motståndare.
Byggaren är `opponent_views` i `meier/session.py`, och klartexten räknas fram i
`reads_with_text` (`meier/match.py`) så orden inte kan glida isär mellan loggen
och vyn. Utan LLM sätter sekreteraren `kind = "okänd"`.

## Protokoll och analysmaskineri

- `meier/protocol.py` – protokollversionen. Poster med annan `version` hoppas
  över; äldre protokoll läses inte och det finns ingen migrering.
- `meier/tables.py` – analystabellerna, ett schema per material (match och
  simulering).
- `meier/query.py` – frågespråket, en implementation över två scheman.
- `meier/analysis.py` – `build_digest` pressar ihop en serie så den får plats i
  modellkontexten, och `ask` skickar frågan och väntar JSON. Digesten slutar med
  vad den **inte** innehåller, så modellen kan skilja tunn data från saknad detalj.

## Kvotraden i Matchserie

Google redovisar aldrig återstående dygnskvot, så `meier/quota.py` räknar appens
egna anrop i `quota.json` under `MEIER_LOCAL_LOG_DIR`. Gränsen är
`MEIER_DAILY_CALLS` (500) och uppskattningen `MEIER_CALLS_PER_MATCH` (80).
Räkningen får aldrig kasta vidare, och den ser bara den här appens anrop.

## Loggen delas i öppet och internt

`describe_entry(entry)` i `meier/session.py` ger `(public, internal)`: raden en
åskådare kan skriva ned, och resten (tärningar, sant eller bluff, titten,
motiveringen). Servern äger etiketterna, `app.js` ritar dem.

## Slutbedömningen i sessionen

`Session._assessment()` fyller `to_dict()["assessment"]` när matchen är klar: en
rad per spelare med `reads`, `profiles` och `note` för den som inte läser. Även
en spelare utan bild får en rad — annars ser det ut som att hen glömts bort.

## Spelarvalet (flikarna Spelarna och Enskild spelare)

Urvalet ligger i processminnet (`app._active`) och nollställs vid omstart till
`STANDARD_SPELARE` (de fasta spelarna). Slumpspelarna står i registret men är
**inte** i standardurvalet. **Klienten skickar alltid `roles`** i anropet: annars
spelar serien standardbordet medan fliken visar användarens kryss.

## Environment restarts wipe global packages

Dependencies are installed globally (no venv). After a container restart
`uvicorn` and `pytest` are gone, and `/tmp` is empty — so `/tmp/askpush.sh` with
it. Fix: `./run.sh` (checks imports, installs from `requirements.txt`, then
starts; `--background` detaches, `--check` tests only) and recreate the askpass
helper from `/workspace/meier-secrets/`. `/workspace` survives; `/home` and
`/tmp` do not.

## The engine is the source of truth

Legality lives in the engine and the player agent, not in a separate judge:
`MeierPlayerAgent._coerce_claim` / `_coerce_unseen_claim` keep every claim valid and
strictly higher, and `Session._enforce_claim` is the engine's backstop for the claim
that actually stands. The tests in `tests/` guard the rules. There is no referee
agent — do not reintroduce a deterministic check as a "judge".

## Commands

```bash
pip install -r requirements.txt
python -m pytest tests/ -q                     # run tests (fast, no network)
python -m uvicorn meier.web.app:app --port 12000
python -m meier.cli announce 2 5 --role david
python -m meier.cli play berit cecilia david
```

## Documents and their audiences

Documentation drifts. This repo keeps the files below that must agree with the
code, and `tests/test_docs.py` enforces it:

| File | Reader | Content |
|---|---|---|
| `README.md` | whoever runs and changes the code | install, CLI, API, config, and the player table |
| `docs/regler/meier-regler.md` | anyone asking "is this a rule or a choice?" | the rules only – no code, no strategy, no modelling |
| `docs/om-meier-simulatorn.md` | a friend who just wants to understand | what it is, rules, players, how the machine is built |
| `docs/spelaren.md` | whoever tunes a player | what each profile value and tactic number does |
| `docs/styrfiler.md` | whoever writes a profile or tactic file | the file format, the keys, the validation |
| `docs/agent-model.md` | whoever tunes the model | formulas, calibration, the belief, the assessment |
| `docs/bluffbilden.md` | anyone asking why the belief is built this way | the design of the belief, and its history |
| `docs/spela-meier.md` | whoever wants to play well | what the results say |
| `docs/att-gora.md` | anyone asking what is left | the idea list, no statuses |
| `docs/regler/granskning.md` | anyone doubting the engine | rule-by-rule audit with measurements |
| `docs/begrepp.md` | whoever writes code, docs or prompts | the terms we use, and the words we do not |

**Antalet är en parameter.** Hur många spelare som sitter vid bordet, och
vilka, väljer användaren i fliken Spelarna; `STANDARD_SPELARE` är bara
startvärdet. Skriv därför inget antal spelare i prosa — registret, urvalet och
appen svarar, och ett tal i texten blir fel nästa gång någon lägger till eller
drar ifrån en spelare. Samma sak gäller antalet profiler och speltaktiker.

**One fact, one place.** Spelarnas tal står i README, vad talen betyder i
`docs/spelaren.md`, hur filerna ser ut i `docs/styrfiler.md`, och historien bakom
bluffbilden i `docs/bluffbilden.md`. De andra filerna länkar dit i stället för
att skriva om samma sak. `test_player_table_lives_in_readme_only` håller den
första av dem på plats.

The rules file is canonical. If code and rules disagree, the code is wrong.
If prose in `docs/om-meier-simulatorn.md` and the rules file disagree, the prose is wrong.

`docs/om-meier-simulatorn.md` describes the machine, not what it produced. It must not
contain win rates, bluff frequencies, match lengths or any other result of a
simulation run – those belong in a report, and they age. It may describe
construction: dice weights, reading caps, roster parameters. `tests/test_docs.py`
enforces the boundary (`test_om_meier_describes_the_machine_not_its_results`).
`docs/agent-model.md` explains the model. It must not quote rates from an
earlier run — how often a raise was a bluff, how often a player won, what a
threshold measured, how many life losses a series produced. Those numbers go
stale the moment a rule or a tactic changes, and a reader cannot tell an old
figure from a current one. What stays is what comes from the game itself: dice
weights, exact probabilities, parameter values, and statements of the form "this
is what the code does". When a number is needed, measure it in the app and say
which game it measured. The same rule applies to `README.md` and to this file.

`docs/regler/granskning.md` records the rule audit: 19 checks, each measured
in running code. It documents one known deviation – the engine accepts a
lower first claim (as the rules allow), but `BasePolicy` never chooses one.
That is a strategy choice, not a rule break, and it means policy players and
LLM players are not perfectly comparable.

When you change a player parameter, a measured statistic, or the dice weights,
update the affected files and let the tests tell you what else broke. The
tests read the markdown as text and compare against `ROSTER`, `describe_params`
and `FACE_WEIGHTS`: `test_docs.py` for README and the two companion docs,
`test_spelaren.py` for every table and anchor in `docs/spelaren.md`. They caught real drift already: the README described roles
that had been deleted, the companion doc claimed a claim the policy never makes,
and it called a round "always ending in a life loss" when the Meier full loop
ends one without.

Three rules that keep the companion doc honest:

- No commands, no installation. It is prose for non-developers. A test
  asserts the absence of `pip install`, `uvicorn`, `pytest`, `curl`, `export`.
- Describe the machine, not its output. The companion doc says what is
  set up: dice weights, reading caps, roster parameters. It does not say who
  wins, how often players bluff, or how long a match runs. Those are results
  of a simulation, they change from run to run, and the project is not hunting
  strategies. Results go in `docs/agent-model.md` or a separate report.
- Every number that stays is a construction number. If a figure would
  change when the players play differently, it does not belong here.

## Conventions

- Code comments and docstrings are in Swedish, matching the domain. Keep them.
- A player's profile lives in four numbers (`försiktighet`, `oförutsägbarhet`,
  `motståndarkoll`, `minne`), never in the player's name. Names are
  deliberately neutral: an evocative label makes
  the model play a caricature of the label instead of playing the game, and then
  you cannot tell whether it wins on tactics or on its name. The old roles
  (Ärlig-Adolf, Rackar-Rakel, …) were removed for this reason.
- `axel` has `uses_llm=False` on purpose. He is the LLM-free reference the
  others are measured against — not a bit-for-bit deterministic one, since his
  `oförutsägbarhet` still varies his play. Do not "upgrade" him.
- The 21-outcome ranking is fixed: 21, 11, 22, 33, 44, 55, 66, 65, 64, 63, 62,
  61, 54, 53, 52, 51, 43, 42, 41, 32, 31. Meier (21) is highest and costs double.
- Agents must always respond with a JSON object; parsing tolerates code fences
  and surrounding text (`llm.parse_json_object`).
- `truth` on an announcement means the claim is at or below the dice
  (`rules.is_true_claim`), not that it equals them. Saying 31 while holding 52 is
  true, just weaker — a call on it still loses for the caller. Only a claim
  *above* the dice is a bluff.
- `decide_claim` has no voluntary bluff. It says `shown` when that is legal, and
  the minimal legal raise (`legal[-1]`) otherwise. There is no valuation step.
- `BLUFF_GAIN` was removed. It made an *uncalled lie* worth 0.5 lives while an
  uncalled *truth* was worth nothing (`p_called * l_lose`, which vanishes as
  `p_called -> 0`). That asymmetry alone produced "raise one step on weak dice":
  making the truth worth the same removed every bluff, and it was a side effect
  of a constant, not a property of Meier. Do not reintroduce it without adding a
  symmetric term for the truth.
- `opponent_factor` was removed from `decide_claim`, and `_call_factor` from
  `StrategicAgent`: both only fed the bluff branch. Reading still works, but
  through `opponent_q` in `decide_response` (bluff tendency, flips 61-63 to
  `syna` against a known bluffer), not through the claim.
- The claim prompt lists every legal claim with its direction against the dice
  (`StrategicAgent._legal_claims_listed`): "högre, alltså bluff", "exakt dina
  tärningar", or "lägre, alltså sant men svagare". Models rank Meier values
  worse than the code does, and without the tags a model called a *higher* claim
  "lägre" in its reasoning. Keep the tags: they stop the stated reasoning from
  contradicting the move.
- The engine coerces illegal model output back to legal moves (e.g. forces a
  higher claim when the rules require it). Keep that safety net.
- A "slå" claim is unseen: the player shakes their *own* cup and does not look
  at their own dice, so the claim is not a truth-or-bluff claim. Only "påstående" and
  "höja" claims where the player actually looked carry the sant/bluff label; any
  claim without a look (a slå, or a forced raise where the claimer chose not to
  look) is labelled "påstående utan att titta" and counted as `unseen`, never as
  `bluffs`, in the stats.
  This is deliberate: it adds a psychological dimension, so `unseen_rate`
  is tracked per role to see whether bidding without a look pays off over many matches.
- Note that pairs (11–66) outrank high singles, so e.g. 44 beats 65. When a call
  looks "wrong", check the ranking before assuming a bug.
- "Deterministic" means `oförutsägbarhet == 0`, not "no LLM". `axel` is the
  LLM-free reference, but his params carry `oförutsägbarhet = 0.2`, so his
  claims vary between runs by design. A test that compares two agents' claims must
  pass `AgentParams(oförutsägbarhet=0.0)`; otherwise it fails ~20 % of runs.
  This bit `tests/test_legality.py::test_agent_without_llm_is_deterministic`,
  which was flaky until it built its own params instead of `AgentParams()`.

## The dice are weighted, so count outcomes, not pairs

`rules.FACE_WEIGHTS` comes from a solid-angle model of the oblong dice, so
1 and 2 are rarer than 3-6. `policy.OUTCOME_P` is the exact distribution and
`policy.CALL_ODDS[claim].p_win` is the true `P(the caller wins)`. Never quote
"x of 36" from a fair-dice count; that was wrong by about four points on 11
(91.7 % vs the real 95.6 %). Read the numbers from `CALL_ODDS` and let
`tests/test_docs.py` compare them.

Two prose traps in the Axel section of the friend doc:

- `axel` carries `oförutsägbarhet = 0.2`, so `decide_full_lap` returns
  "unseen" about 10 % of the time. The text must not say he never declines to
  look. The tables only hold at `oförutsägbarhet = 0`.
- The example part has all three players following the rule-engine policy, so
  it must be labelled as constructed. In a real match Berit and Cecilia decide
  with the model. The moves are pinned by
  `test_axel_section_example_part_moves_match_the_policy`.

## An LLM player never falls back to the rule engine

This is a simulator, not a hardened game server. The numbers only mean
"what the model does" if the model actually answered. So the old silent
fallback to `BasePolicy` is gone.

- `StrategicAgent._ask` makes `DECISION_ATTEMPTS` (3) attempts per decision.
  Unparseable JSON and illegal values count as attempts, with the error fed
  back into the next prompt. Bad JSON is not a transport failure: try again.
- A transport error (`LLMError` from the client) aborts at once. The client
  already retried with backoff, so waiting again can block a decision for
  minutes.
- When attempts run out, `LLMError` is raised and the match aborts. The web
  API turns it into HTTP 502 with the player and decision in the message.
- `make_player(key)` refuses to build a non-Axel role without a client.
  `make_rule_player(key)` (and `--no-llm`) is the explicit rule-engine path.
  Keeping those two separate is what stops the silent path from reopening.
- `corrected` no longer means "the model failed". It only carries the
  session-level correction in `Session._enforce_claim` (see `player.py`), so do
  not use it as a health signal for the LLM path. Read the 502 instead.

## Profile parameters were renamed

The old names `risk` and `press` are gone. Current fields on `AgentParams` are
`försiktighet`, `oförutsägbarhet`, `motståndarkoll` and `minne`. On `OpponentProfile`
the pair is `call_rate` (was `risk`) and `bluff_rate` (was `press`),
and the factor helpers are `call_factor` / `bluff_factor` with
`START_CALL_RATE` / `START_BLUFF_LEVEL` (was `NEUTRAL_RISK` / `NEUTRAL_PRESS`).
Bluffing is **not** a parameter at all, and `BasePolicy` never bluffs on
purpose: it claims `shown`. Lying only happens when the rules force a raise the
dice cannot cover.

Watch the two traps when touching this:

- Swedish prose still says "undviker risk" and "sätter press". That is correct
  language about behaviour, not a stale identifier. Only change backticked
  identifiers and code.
- `tests/test_docs.py` used to allowlist `"risk"` and `"press"` so percentage
  lines in the companion doc would pass. Once the doc stopped using those
  words the entries were dead weight and were removed. If you add a percentage
  line to that doc, add its context word back deliberately.

## Environment notes

- Appen talar direkt med Gemini. Det gamla agent-server-proxyt är borta, och det
  finns ingen väg tillbaka till det.
- Modeller: `gemini-3.1-flash-lite` (snabb, generös kvot) och `gemini-3.8-flash`
  (tyngre, ibland 503). Nyckeln ligger i `/workspace/meier-secrets/gemini.key`
  (mode 600) och läses av `run.sh`. Gratisnivåns promptar får användas av Google
  för att förbättra modellerna — okej för ett tärningsspel, inget annat.
- En 503 kommer i skurar som varar minuter. Klienten försöker tre gånger och
  `MEIER_FALLBACK_MODELS` gör att nästa modell prövas i stället. Modellen som
  senast svarade går först i kedjan, så bytet betalas en gång.
- **Det finns ingen `BasePolicy`-fallback för en LLM-spelare.** Ger klienten upp
  kastar `StrategicAgent._ask` `LLMError` och matchen avbryts; matchen får inte
  fortsätta på en regelspelare medan den påstår sig mäta modellen. `--no-llm` är
  det uttalade sättet att spela regelspelare.
- Appen ligger på port 12000, och `/api/health` svarar alltid 200 med `llm`-flagga
  (en 500 vid saknad nyckel fick panelen att starta om en frisk app).
- Sandlådan pausas efter 20 minuters tystnad i konversationen. Appens LLM-anrop
  och pollningen räknas inte som aktivitet, så en serie som kör medan ingen
  skriver kan dödas mitt i. Klara matcher är incheckade, så inget färdigt går
  förlorat. Håll serier under fönstret eller kör CLI:t lokalt.
- Analysfliken håller inlästa protokoll i processminnet; de är borta vid omstart.
- Push: se "Incheckning: gör så här" — tokenfilerna i `/workspace/meier-secrets/`
  och `GIT_ASKPASS`, aldrig `create_pr`.
- Hemligheter för konversationen bor i agent-servern
  (`/api/settings/secrets`), inte i skalet. Namnet måste vara en giltig
  skalidentifierare — ett bindestreck gör värdet oanvändbart som variabel.

## Autostart efter container-vila

Utifrån nås appen på `https://work-1-ahyxnirhxezwpjrb.prod-runtime.all-hands.dev/`
(port 12000; `work-2` är reserv när en testinstans körs vid sidan om). Värdnamnet
har en slumpdel per sandlåda och står i konversationens miljöinformation.

Vid nästa besök startar containern om men inte appen: den installeras under
`~/.openhands`, som ligger på overlay och nollställs. Bara `/workspace` är
beständigt. Lösningen är SessionStart-kroken `.openhands/hooks.json` +
`.openhands/hooks/start_meier.sh`, som installerar om Canvas-panelen och startar
appen om den inte svarar. Agent Canvas läser filen och skickar `hook_config` med
konversationen; en konversation skapad direkt mot API:t utan `hook_config` kör
inga krokar.

Kroken är idempotent (den kollar `/api/health` först) och återanvänder
`run.sh --background`. Logg: `/workspace/meier-logs/start-hook.log`. Manuellt:
`./run.sh --background`, sedan `./canvas-app/install.sh`.

## Startpanelen i Agent Canvas

`canvas-app/` är en sida i Canvas med Start/Stop/Refresh. Den anropar
agent-serverns bash-endpoint via `host.agentServer.request`, så Canvas sköter
auth och ingen hemlighet ligger i appen. `./canvas-app/install.sh` installerar
och aktiverar.

- Panelen startar appen själv när Canvas laddar den (`activate` → health-koll,
  annars hela starten). Health-kollen först är det som gör det säkert: en ren
  start skulle döda en pågående match vid varje sidladdning.
- Panelregistret ligger i `~/.openhands/canvas-extensions/`, som nollställs vid
  omstart. SessionStart-kroken installerar om den; annars `install.sh`.
- Fällan: `pkill -f 'uvicorn …'` dödar sitt eget skal. Använd
  `pkill -f '[u]vicorn meier.web.app'`. `pkill` återvänder innan porten är fri,
  så Start stoppar, väntar på tyst port och startar sedan.
- Panelen ligger under `/canvas` (`/canvas/extensions/meier-startpanel/meier-start`),
  och `nav_label` i manifestet ignoreras — sidtitel används.

## Slumpspelarna (2026-12-10)

Fyra platser vid bordet där profilen inte är bestämd i förväg.

- `spelare/slump1.yaml`–`slump4.yaml` har `slump: true` och pekar på profilen
  `slump`, vars tal är en mall. `meier/slump.py` drar de tre talen jämnt mellan
  0 och 1 (två decimaler) och väljer en taktik ur `taktiker/` med samma
  sannolikhet. I protokollet står `players[].profil` då som `dragen`.
- **En match** drar nytt varje gång. **En serie** drar en gång, före första
  matchen, och behåller värdena. Seriens siffror ska beskriva ett drag, inte
  ett medelvärde över slumpade profiler.
- Draget är inte seedat. Det som går att läsa efteråt är vad som faktiskt
  gällde: `players[].params`, `players[].taktik` och `players[].slump` i varje
  protokollpost.
- `meier/kvitto.py` skriver profilen och resultatet som ren text, i fliken En
  match och fliken Matchserie.
- Fällan: `/api/session/new` bygger spelarna själv när en slumpspelare är med,
  eftersom profilen ska dras om. En testfixture som lämnar kvar alla nio i
  `_active` får då **riktiga** LLM-agenter i stället för sina egna, och nästa
  test hänger i kvoten. Nollställ därför till `web_app.STANDARD_SPELARE`.

## Match logs are checked into a separate GitHub repo

Serierna checkas in i `aieuren/meier-simulator-logs` (privat), klonad på
`/workspace/meier-logs` — utanför kodrepet, så de två inte blir nästlade.
Modulen är `meier/logrepo.py`; en fil per serie, `<ÅÅÅÅ-MM-DD-HHMMSS>.jsonl`, så
två körningar inte kan kollidera. Token ligger i
`/workspace/meier-secrets/logs.token` och läses av en credential-helper via
`-c`, så värdet aldrig hamnar på kommandoraden.

- Incheckningen är **alltid på**. `check_in` finns kvar i modellen bara så en
  gammal klient inte ska tappa sin serie. `MEIER_LOGS_PUSH=0` är en
  nödbroms för tester och en trasig remote, inte ett val i gränssnittet.
- Går repet inte att nå skrivs serien till `MEIER_LOCAL_LOG_DIR`
  (`/workspace/meier-runs`), och `push_status` säger var den hamnade. Ett
  pushfel får aldrig döda en körning.
- `LogRepo._oversized()` (mot `MAX_PUSH_BYTES`, 95 MB) hoppar över väntande
  commits före push: ett protokoll på 1000 matcher blev 115 MB, och GitHub
  avvisar filer över 100 MB. En serie över ~800 matcher bör delas, och en fil
  som redan ligger i historiken blockerar fler pushar tills den tas bort.
- `last-series.json` gör att status, nedladdning och sammanfattning fungerar
  efter en omstart (`restored: true`).
- Det finns ingen stopp-endpoint: döda uvicorn-processen och städa klonen.
- En serie som står på `done: 0` i en kvart är oftast kvot eller 503, inte en
  bugg — `MEIER_MAX_RPM` (15) delas av alla trådar. Kolla med ett enskilt
  `LLMClient().complete(...)` innan du misstänker appen.
- Testerna använder ett lokalt bare-repo via `MEIER_LOGS_REMOTE_URL` och en
  autouse-fixture som pekar loggvariablerna mot `tmp_path`. Efter en svit:
  `git -C /workspace/meier-logs rev-parse HEAD` ska vara oförändrat.

## The machine: one policy core, many profiles

Registret bor i `meier/agents/roster.py`, och talen för varje spelare står i
tabellen i README (som ett test räknar om ur registret). Varför varje par finns
— Berit mot Axel, Johan mot David — står i `docs/agent-model.md` §9.

Invarianten som är lätt att bryta:

- Namnen är neutrala med flit. En värderande etikett säger åt modellen vem den
  ska *vara*, och då går det inte att veta om profilen vinner på taktik eller
  etikett.
- Axel är BASE: deterministisk, utan LLM, och får förlora ofta.
- LLM:en äger draget. `legality.py` räknar upp de lagliga dragen och avvisar
  resten, så en spelare kan aldrig bryta reglerna. Ett otydbart svar försöks om
  `DECISION_ATTEMPTS` gånger och ger sedan `LLMError` (HTTP 502).
- Inget tyst omskrivande. `decide_claim` väljer bland de lagliga påståendena
  direkt; förut skrev motorn om 47,9 % av dem utan spår. Noll nu, låst av
  `test_legality.py`.
- `slå` är inte lagligt mot Meier, och `legality.response_actions` tar bort det.
- Sekreterare mot läsare: `OpponentTracker` skriver bara ned offentligt spel i
  tal; läsaren (LLM:en) tolkar. Läsaren får `tracker.evidence(player)` och aldrig
  sessionsloggen, så den kan inte se dolda tärningar.
- `OpponentProfile` har absoluta tal (`call_rate`, `bluff_rate`). Okänt är
  `None`, aldrig 0 och aldrig 0,5 — ett saknat värde får inte se ut som en
  observation. Konfidensen räknas per fält och per spelare med vikten
  `n / (n + 6)`.
- Nivåerna grupperas i fyra band **efter rang** (`LEVEL_BANDS`); 21 är högst och
  31 lägst. Utan facit i bandet är spelarens frekvens bordets, alltså ratio 1,0.
- `minne` styr hur långt bak bilden läses: ett antal senaste avslöjanden per
  motståndare, eller hela serien när nyckeln saknas. Fönstret gäller
  avslöjanden, inte påståenden — gör det inte till en färskviktsmodell.
- Mätning utan LLM: `decide_with_llm=False` och `read_with_llm=False` är två
  oberoende brytare; `python3 -m meier.cli match … --no-llm --count 200` är den
  snabba, deterministiska vägen. Citera aldrig en standings-tabell härifrån —
  den blir fel så fort en taktik ändras.

# Fast, deterministic self-play (no LLM) — the default for measurement
python3 -m meier.cli match axel berit cecilia david --count 200 \
    --no-llm --out /tmp/meier_eval.jsonl
```

David has the highest `motståndarkoll` (0.80), so the opponent picture weighs
most in his belief: 0.80 of it against 0.50 for Cecilia and Elsa and 0.30 for
Helge. Standings from before 2026-11-26 (when `statistiktilltro` and
`förutseende` were merged into `motståndarkoll`) are not comparable with later
ones. Measure the standing with the command above instead
of quoting a table here: the numbers go stale as soon as a tactic or a rule
changes.

## Två analysflikar: Matchanalys och Simuleringsanalys

Båda frågar en LLM på samma sätt men mot olika material: matchprotokollen i
`matchserier/` respektive simuleringsraderna i `simuleringar/`. Kärnan är
`analysis.ask_tables`; `query.run` tar sitt schema, så frågespråket finns i en
implementation. Simuleringens filnamn bär tidsstämpeln efter `FILPREFIX`.

## Profilens fyra tal har svenska namn, i filen och i koden

Profilens andelar heter `försiktighet`, `oförutsägbarhet` och `motståndarkoll`,
och förmågan `minne` — samma ord i `profiler/*.yaml`, i `AgentParams` och i
`params` i loggen. Det finns ingen översättningstabell: nyckeln i filen *är*
fältets namn, som för taktikens tal. Därför finns ingen bakåtkompatibilitet
heller: `försiktighet`, `oförutsägbarhet`, `motståndarkoll` och `minne` läses
ingenstans annat, och `statistiktilltro` och `förutseende` avvisas. Loggar och
simuleringsrader från före bytet har kvar de gamla nycklarna i `params` och får
migreras om de ska analyseras.

Analysschemat (`tables.py`, `simanalys.py`) har kvar engelska som sina egna
ord: `guessed_<egenskap>`, `true_<egenskap>` och `<egenskap>_error` bär den
svenska egenskapen i mitten, medan kolumnnamn som `call_rate` och
`revealed_bluffs` är engelska. Det är schemats språk, inte profilens.

## Bedömningen görs åt alla, vikten avgör om den syns

Bilden byggs för varje spelare, även den med vikten 0, så analysen får en
bedömare per spelare. `opponent_profile` lämnar den aldrig till en spelare med
vikt 0, så draget är oförändrat. Klartexten för vikt 0 säger "bedömer men
använder det inte", och `test_docs` jämför README mot `describe_params`.

## Bedömaren följer vikten, i alla vägar

Regeln bor i `agents.reader.make_reader`: vikten 0 ger en **räknande** bedömare,
annars en modell. Både `StrategicAgent.__init__` och `make_players` går genom
den, så samma kryss ger samma metod oavsett vilken väg som byggde spelarna.
`tests/test_reader.py` låser båda vägarna.

## Filip och taktiken beräknande

Filip är en framsimulerad profil enligt användaren, alltså ett resultat och inte
en kontrollerad variant; dokumenten ska inte förklara honom som ett undantag.
Två riktningar som är lätta att ta fel på:

- **`värdet_av_annans_liv` är hur mycket en syn kan vinna, inte hur rädd spelaren
  är.** Låg vikt ger få synar.
- **`försiktighet` är hur dyrt spelarens eget liv känns**, alltså vikten
  `0,5 + försiktighet` på förlustsidan i alla tre svaren. Den säger inget om hur
  mycket en syn kan vinna.

## Görel och delad speltaktik

Görel delar taktikfil med Filip, och det är tillåtet: provet kräver att just
Filip, Görel och Helge delar `beräknande` och att ingen annan får `default`.

## Fyra egenskaper gissas, en i taget

`OpponentProfile.guessed` bär spelarens **tro** om motståndarens fyra
egenskaper (`TRAITS`), och varje egenskap gissas ur det som hör till just den —
ingen gissning lånar underlag från en annan. En egenskap som underlaget inte
räcker för **utelämnas**, aldrig 0,5, som skulle läsas som "medel". Det kräver
att spåraren ser vad och vem ett svar gällde: `observe_decision(player, action,
claim=..., holder=...)`. Gissningarna styr inga trösklar; de når agenten som
text och loggen som data.

## Helge kom ur en mätning

Helges tal är användarens simuleringsstudie, inte agentens. Han delar taktiken
`beräknande` med Filip och Görel, och `tests/test_taktiker.py` kräver att just
de tre delar den. Han är inte med i simuleringsbordet (`bordet()`), så gamla
simuleringsfiler är jämförbara.
