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
- En **profil** är de sex profilvärdena (`caution`, `statistics_trust`,
  `unpredictability`, `opponent_profiling`, `förutseende`, `minne`) plus en
  **speltaktik**: en mall och dess tal. "Persona" och "personlighet" är bortlagda
  ord (2026-12-03), och `personality.py` heter nu `profile_text.py`.
- Profilen gäller hela matchen och hela serien. Parametrar och speltaktik får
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

- `meier/rules.py` – game rules. Single source of truth for the ranking order,
  claim comparison, and call resolution. Change rules here only. The dice are
  elongated (length/width = `DIE_ELONGATION` = 1.3). `_face_weights` derives
  each face weight from its solid angle seen from the centre of mass, so faces
  3-6 (the long sides) are 1.562x as likely as 1-2 (the square end faces).
  Solid angle is the chosen model (2026-11-22); the older area model gave 1.3
  and was dropped. Every probability in `meier/policy.py` is derived from
  `FACE_WEIGHTS`, so changing the die shape moves all of them. See
  `docs/agent-model.md` §3.0. Odd and even stay equally likely, since 1/2 sit
  on the ends (one odd, one even).
- `meier/llm.py` – LLM client, Gemini only. Key via
  `GEMINI_API_KEY`/`GOOGLE_API_KEY` (or `$MEIER_SECRETS_DIR/gemini.key`).
  This is the only provider; see "LLM-provider: Gemini only" below. Gemini
  uses the OpenAI-compatible endpoint
  `https://generativelanguage.googleapis.com/v1beta/openai`.
  `LLMClient.last_usage` holds the token count from the last call. Without a
  key, `LLMConfig.from_env()` raises `LLMError`. There is no fallback to the
  OpenHands agent-server. Keep `MEIER_FALLBACK_MODELS` names in the same
  provider family as the key; `run.sh` sets them per provider.
- `meier/session.py` – the one engine: full flow to a call (roll → raise
  (new shake) / pass → forced raise → call), random player order, and the log.
  The log is built downward: each shake starts with a `kind="roll"`
  entry (the dice, pure input), then one `kind="action"` entry per answer (claim,
  raise, pass, or call), and after a call a `kind="life"` entry (who lost how
  many lives, and how many remain). Every `kind="life"` entry also carries a
  `standings` snapshot (each player's name, role and remaining lives, in seating
  order) so the UI can show the life tally right after each call. When the match
  ends, `_finish()` appends one `kind="game_over"` entry naming the winner, and
  `to_dict()` adds `standings` and `winner` at the top level (the game-over row is
  not counted as a player action by the analysis). Every action entry carries
  `accepted_claim`
  (the claim the player answers) next to `claim` (the claim they then say), so the UI
  can show "Slår över X, säger Y" as separate parts. `to_dict` also reports
  `order` and `starter` so the UI can show the seating and who begins.
  A Meier claim that comes back a full lap un-called closes the round without
  a life change: `_log_lap()` appends one `kind="lap"` entry (the claim, who
  now re-shakes, and `declined` — everyone who passed instead of calling), and
  the next round starts with the same player. An omgång therefore ends in
  exactly two ways, `syna` or `meier_varv`; the match's end is a flag on the
  round row (`sista`), not a third ending.
  `advance()` does one gated step;
  `run_to_round_end()` runs to the end of the current round (a call, or a new
  round after Meier), `run_to_call()` runs the whole flow to the next call, and
  `run_to_end()` plays the whole match to a winner.
  The web UI moves the *Ett drag* button into the log so it sits under the
  latest dice roll; the *Till slut på omgång*, *Till syn* and *Hela matchen*
  buttons run multiple steps at once (all four controls are disabled while a
  call runs). When a raise is not strictly higher than the previous claim,
  `_enforce_claim` replaces it with the smallest legal raise.
- Call responsibility: the player who loses a life on a call is the one who
  *holds* the claim — the last player to say or pass the claim — not necessarily the
  one who first set it. `Session.holder` tracks this and is updated on every claim,
  shake without a look, forced raise, and pass. The next round starts with the active
  player *before* the loser in turn order (`_previous_active`).
- `meier/agents/base.py` – `Agent`/`Role` base classes.
- `meier/agents/player.py` – `MeierPlayerAgent` and the role registry. The agent
  is the source of truth for legality: `_coerce_claim` and `_coerce_unseen_claim`
  keep every claim valid and strictly higher, and `Session._enforce_claim` is the
  engine's backstop. The tests guard the rules.
- `meier/web/app.py` + `meier/web/static/` – web UI and JSON API. The UI has
  ten tabs: *Om simulatorn* (what the parts are), *Profilen*, *Speltaktiken*,
  *Spelarna* (one card per player, with name, description, and style),
  *Enskild spelare* (one player answers a roll),
  *En match* (the interactive session), *Matchserie* (run a
  series of matches and show per-player statistics plus a downloadable JSONL
  protocol), *Matchanalys* (ask questions about loaded match protocols),
  *Spelarsimulering* (many series in a row, with a fresh draw of the
  slump players before each one; see `meier/simulering.py`) and
  *Simuleringsanalys* (the same, against the simulation runs; see
  `meier/simanalys.py`). The analysis tab always sits right after the tab whose
  material it reads.
  `/api/roles` returns each role's `style` too, so the
  first tab can show the full character text. Tab switching just toggles
  `[hidden]` on `.tab-panel`; a single `[hidden] { display: none !important }`
  rule near the top of the stylesheet makes the attribute win over any
  `display` rule, so a hidden panel or a hidden heading never shows through.
  A match series is hundreds of LLM calls and takes minutes, so
  `/api/matches/run` starts a background thread and returns at once; the client
  polls `/api/matches/status` (field `running`) and renders matches as they
  finish. Only one series runs at a time (a second start gives 409). Matches are
  played one at a time, in order, because the table remembers between matches;
  the JSONL file is written line by line as matches finish, so the download
  works mid-run. Every
  finished match is committed and pushed to the log repo (see below); the
  outcome lands in the status field `push_status`. Check-in is not optional:
  the `check_in` request field is ignored, and the series only falls back to
  local disk when the repo cannot be reached. A push failure never fails the
  run.
  `/api/announce` takes `previous_claim`. With no previous claim the player has
  peeked and simply announces. With a previous claim the call is a *slag* and
  goes through `announce_shake`, so the look choice is not skipped. 21 –
  Meier cannot be raised: that request returns 400, and Meier is left out of
  the "tidigare påstående" list in the UI.
- `meier/match.py` – batch play of many full matches between the roles, for
  strategy analysis. `play_match` plays one match to the end via
  `Session.play_to_end()` and returns a `GameRecord`; `run_matches` yields a
  series on one shared table, one match at a time; `write_jsonl`/`read_jsonl` persist one
  match per line; `summarize` aggregates a series per role (win rate, bluff
  rate, raise/call rates, call success, lives lost). `GameRecord.events` is the
  full session log (`LogEntry.to_dict()`), which carries the analysis fields
  (`accepted_claim`, `proposed`, `corrected`, `unseen`, `lives_lost`, `lives_left`,
  `actor_lives`, `active_players`, `caller_loses`). Tests swap the module-level
  `_new_agents` factory for scripted agents.
- `meier/simulering.py` – player simulation: many series in a row, where the
  slump players get a **new draw** before each series (`run_matches` draws once
  per call, so one call per simulation is all it takes). Only the drawn profile
  (four numbers plus the tactic) and the key figures are kept — one JSONL row
  per simulation, wins first; the matches themselves are dropped. That is the
  whole difference from `meier/match.py`: the series logs every match, the
  simulation logs one row per series. The board is **fixed**:
  `simulering.bordet()` is Axel plus every role with `slump: true` in the
  roster. The selection in the *Spelarna* tab does not apply here (the user
  asked for that 2026-12-11), and the endpoint takes no `roles` field.
  `/api/sim/run`, `/api/sim/status` and
  `/api/sim/download` back the *Spelarsimulering* tab, and the job runs in a
  background thread like the series. The local file goes to
  `MEIER_LOCAL_LOG_DIR` (`/workspace/meier-runs`) and stays there for the
  download; when the run is done the whole run is checked in **once**, as one
  file under `simuleringar/` in the log repo (`simulering.checka_in`). The
  folder is deliberate: one row per simulation is a different kind of content
  than a match protocol, so it must not mix with the series logs, which live in
  `matchserier/` (`logrepo.MAPPA` + `logrepo.series_dir()`). The local copies
  live in the same directory as the series and are skipped by the analysis list
  (`simulering.FILPREFIX`). A failed push leaves the local copy and says so in
  `push_status`.
  `filnamn` writes the stamp in UTC, like the series names. `last-sim.json`
  points at the file, so the tab shows the last run (and how the check-in
  went) after a restart. There is no total across the run's simulations — the
  user dropped it 2026-12-11 ("inte meningsfullt att veta att exempelvis
  Slumpen 2 vann mest över flera simuleringar"); one row per simulation is the
  whole report.
- Äldre protokoll läses inte. `meier/legacy.py` är borttagen, `format`-fältet
  finns inte, och poster med annan `version` hoppas över (se avsnittet
  "Protokoll v3 och analysmaskineriet" nedan). Skriv inte tillbaka en
  migrering utan att först fråga: loggen är arbetsmaterial.
- `meier/cli.py` – command line entry points (`announce`, `decide`, `play`,
  `session`, `match`, `summarize`).
- `meier/analysis.py` – analysis of collected match protocols. `build_digest`
  turns a list of `GameRecord.to_dict()` records into a compact summary
  (per-role stats from `summarize`, plus action/claim/outcome distributions and a
  per-match series) so it fits in the model context — the full event logs do
  not. `render_digest_text` formats it for the prompt (and for the UI). `ask`
  sends a question with the digest and expects JSON
  (`{"answer", "chart", "followups", "cannot_answer"}`); `_clean_chart` drops
  charts the frontend cannot draw, and `cannot_answer` (a short Swedish note,
  else null) is surfaced as a warning when the question needs detail the digest
  does not carry. `render_digest_text` also ends with a "VAD SAMMANSTÄLLNINGEN
  INTE INNEHÅLLER" section listing what the digest omits (raw rolls, per-claim
  detail, agent reasoning), so the model can tell a missing-detail question from
  a thin-data one. `AnalysisStore` keeps the loaded records grouped per source
  file, so a single log can be dropped again when the user unchecks it. The
  chart types are `bar` (`labels`/`values`), `line` (`labels`/`series`) and
  `table` (`columns`/`rows`); the frontend renders them as plain SVG. Records
  are loaded from logs already checked into the log repo: `/api/analysis/logs`
  lists them (`LogRepo.list_logs`, with `games` and `loaded`) and
  `/api/analysis/select` sets the selection — chosen names are read in,
  dropped names are removed (`LogRepo.log_path` rejects anything outside the
  clone).
- Simulation analysis (`meier/simanalys.py`). Same ask loop as the match
  analysis but other tables, because a simulation row is one summarised
  simulation, not a match: `simulation` (one row per run of the series) and
  `sim_player` (one row per player and simulation, with the drawn parameters,
  tactic and rates). The two modules share the machinery in `analysis.py`:
  `analysis.ask_tables` takes the digest text, the schema, the two prompts and
  an `AnalysisStore` built with `parse`/`build_tables`/`digest_builder`/
  `count_key`. `query.run` takes a `schema`, so the query language is one
  implementation over two schemas. Endpoints: `/api/simanalysis/logs`,
  `/api/simanalysis/select`, `/api/simanalysis/data`, `/api/simanalysis/ask`;
  files are read from `simulering.map_path(repo.directory)` and from the local
  runs directory, and the timestamp in the list comes from the part of the
  filename after `simulering.FILPREFIX`. In the frontend the two tabs share
  `askFlow`, `renderAskResult`, `renderQueryBox` and `analysisEls`, because the
  elements are named `<prefix>Question`, `<prefix>Answer` and so on.
- Drill-down in the analysis tab. `/api/analysis/matches?source=` returns the
  match briefs of one log without events, and `/api/analysis/match?source=&game=`
  returns one match with `rounds_list` (from `match.group_rounds`). Both resolve
  the source on disk, so the drill-down works after a restart when the in-memory
  store is empty. `match.group_rounds` buckets events by `round` and adds
  `rolls`, `lives_lost` and `losers` per round; a round can hold several rolls
  when the claim goes a full lap, so the header shows start dice and, when they
  differ, final dice. The frontend opens three levels (source → match → round →
  event) lazily via `attachDrill`/`drillKey`, and remembers open rows across
  redraws.
- `tests/` – unit tests. No real LLM calls; `FakeLLM`/`ScriptedAgent` are used.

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
  `annans_liv_vikt`. Skalan är ankrad i liv: att förlora ett eget liv är −1, och
  någon annans liv väger `annans_liv_vikt`.

Bortlagda ord är `livsöverskott`, `livsvärde` och "värt i liv"; de står i andra
sektionen av `docs/begrepp.md`. Nyckeln heter `svaj_i_spelvärde` (hette
`svaj_i_liv` till 2026-11-26), och loggraden säger "i spelvärde" och "vägde 0,30
lägre".

## Sex profilvärden (ordbeslut 2026-11-26)

Profilen beskrivs som **sex värden**: `caution`, `statistics_trust`,
`unpredictability`, `opponent_profiling`, `förutseende` och `minne`. Fem mäts
från 0 till 1, och `minne` anges i antal avslöjanden. Säg inte "fyra tal och två
förmågor": det räknar sex värden som fyra plus ett tillägg, och det var just den
räkningen som fick `spelaren.md` och resten av dokumenten att säga olika saker.

"De fyra andelarna" får stå kvar där texten räknar tabellkolumner eller talar om
vad en simulering drar, för det är vad tabellen och dragningen visar. Där texten
beskriver profilen är det sex.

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
ett tal, `bluff_oppning`, och inte en hård nolla.

`BasePolicy.belief(claim, opponent_q, situation)` svarar `tal.bluff_oppning` när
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
  `bluffkliv` flag picks the path: `minsta` takes the smallest legal raise (the
  cheapest lie, readable on the step), `tärning` draws from `OUTCOME_P` over the
  legal claims — the same distribution an honest raise has, so the step carries
  no information. No share, no `unpredictability`: the flag is the whole choice.
  See `docs/agent-model.md`.
- `decide_raise(claim)` — shake without a look, dice unseen. Follows the *same*
  flag, so a blind raise looks like a looked-at one. It used to draw uniformly
  over the steps, driven by `unpredictability`; that was the asymmetry, and it is
  gone. There is no "true level" to sit just above when the dice are unknown.

`unpredictability` now only drives `jitter()` (the noise on the three values) and
`avstår_titten()` (`avstå_titt_andel`), which both `decide_shake()` and
`decide_full_lap()` ask: the chance to decline the look is the same whether the
player shakes on someone else's claim or gets the bägare back after a full lap.
It does not touch the claim, and it
should not: a raise size is a tactic, not a personality. Do not reintroduce a
share that mixes the two paths — a mixture is what made half the bluffs sit on
one step regardless of whether anyone could read them.

The step is public, and since 2026-11-26 the engine passes it to whoever has to
answer: `Session.kliv_of` computes `rank(previous_claim) - rank(claim)` and
`decide(..., kliv=...)` carries it to `policy.belief`, which blends it in through
`Tal.klivvikt` and the three-class curve `kliv_ett/kliv_mellan/kliv_stort`. All
four default to 0, so the behaviour is unchanged until a tactic sets them. Meier
is not exempt from the troliga höjningen.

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
`taktikregler` list. `profiler/<nyckel>.yaml` owns name, description, the four
parameters, the two abilities (`förutseende`, `minne`) and the tactic choice. The formula stays in `meier/policy.py`, and
that is deliberate: a parser for a single formula costs more than it gives.
Do not move the formula into the file without a second formula to justify it.

Two things follow. Changing a number is a configuration change, not a code
change, so the tests must not hardcode 0.13 anywhere — read it from `Tal`. And
`tests/test_taktik.py` compares the file's numbers against the defaults and
demands identical decisions for every claim; run it whenever you touch the
formula, the numbers, or the rule list.

The file's keys say what they are (2026-11-27): `namn`, `spelregler`,
`beskrivning`, `antaganden`, `beteende`, `taktikregler`. `minne` and
`förutseende` were tactic keys until 2026-11-26, when they moved to the profile:
they are abilities, not a way of playing, so a tactic file that writes them is
now rejected as an unknown key. A rule is
`om: <villkor>` and `gör: <drag>`, read top to bottom, first match wins. The
`beteende` block is the only one that holds something besides numbers: the
`bluffkliv` flag.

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

`profiler/<namn>.yaml` läses en gång vid import (`ROSTER = _bygg_roster()`), så en
ändrad profil slår igenom först när appen startas om.

Automatiskt, utan kodändring:

| Ändring i profilen | Var det syns |
| --- | --- |
| `name`, `description` | första raderna i systemprompten |
| `caution`, `statistics_trust`, `unpredictability` | `DIN SPELSTIL` (nivåord och talet, t.ex. "medel (55 av 100)") och `SÅ SPELAR DU` |
| `reading = 0` | ingen motståndarbild alls, trots att det finns en tracker |

En sak ändras inte av en profil:

- Nivåorden och meningarna i `profile_text.py` är skrivna för hand. Talet skrivs
  ut i klartext, men prosan byter först vid 0,2, 0,4, 0,6 och 0,8. Att ändra
  0,50 till 0,55 byter bara siffran.

Speltaktiken når också prompten, via `taktik_text()` i `DIN SPELTAKTIK`. Gränsen
går mellan tal om bordet och trösklar i formeln:

- `TILL_PROMPTEN` — `synrisk_lägst`, `synrisk_högst`, `bluff_oppning`,
  `avstå_titt_andel`, `annans_liv_vikt`, plus taktikens egen `beskrivning`.
  Meningarna är samma som taktikfliken visar (`MENINGAR`), så gränssnitt och
  prompt kan inte säga olika saker.
- `BARA_MEKANIK` — `synförsprång`, `svaj_i_spelvärde`.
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

## The OpenHands agent-server proxy is gone (removed 2026-11-17)

Earlier the app could fall back to the local agent-server proxy
(`http://127.0.0.1:60000/v1/chat/completions`, model `openhands_<profile>`).
That path is deleted. Every request there started a whole OpenHands
conversation, so a match filled `/var/openhands/conversations` with hundreds of
conversations. `LLMConfig._from_provider_env()` now accepts only `gemini` and
raises `LLMError` when no key exists.

Consequences to keep in mind:

- There is no proxy fallback. Without `GEMINI_API_KEY`
  (or the key file) the app fails fast with a clear message instead of quietly
  spending a conversation per call.
- The self-healing profile logic (`_MissingProfile`, `_ensure_profile`,
  `profile_name`) and the session-key helper are removed. Do not reintroduce
  them; the agent-server proxy is not a supported backend for this app.
- The old proxy added a large fixed prompt overhead (~17.4k tokens) per call.
  That cost is gone with the proxy.

`LLMClient.last_usage` still reports the real token count per call, and
`total_usage` sums a client's calls.

## Cleaning up conversations: two stores, not one (2026-11-17)

The fallback left conversations in two places, and the Agent Canvas sidebar
lists the cloud one:

1. Local agent-server – `/var/openhands/conversations/<hex32>/`. The
   agent-server builds an in-memory registry from this directory at start, so
   deleting a directory by hand does not lower `/api/conversations/count` until
   the next restart. Delete through the API to keep the registry in sync:
   `DELETE http://127.0.0.1:60000/api/conversations/<uuid>` with header
   `X-Session-API-Key: $SESSION_API_KEY` (the key is in pid 1's environ).
2. OpenHands Cloud – the sidebar's list. These are real cloud objects, so
   they survive any local cleanup. Use the cloud API:
   `GET /api/v1/app-conversations/search?limit=100` (max 100 per page, follow
   `next_page_id`) and `DELETE /api/v1/app-conversations/<id>`, both with
   `Authorization: Bearer $OPENHANDS_API_KEY`. `.../count` gives the total.

Deleting a local directory by hand only removes disk usage; the cloud entry and
the in-memory registry stay. Do both stores. `OH_CONVERSATIONS_PATH` points at
the local one; the cloud base is `https://app.all-hands.dev`.

## Token accounting and Gemini rate limits (measured 2026-11-17)

- Each `LLMClient` keeps `total_usage` (accumulated) and `calls`. A match has
  one client per agent, so `_match_usage()` sums them into `GameRecord.usage`
  (`total`, `calls`, `by_role`). `summarize()` aggregates this as `tokens`
  (`total`, `per_game`, `calls_per_game`), shown in the CLI and the web summary.
- Real match via the web app (Gemini `gemini-3.1-flash-lite`, 8 rounds):
  62 018 tokens over 82 calls (~756 tokens/call). Earlier log
  files show 94–197 calls per match (8–13 rounds), so budget ~60–120k tokens
  and ~100–200 calls per match. Roles that reason more (e.g. `kalkyl`) are
  the costliest.
- Gemini free tier is 15 requests/minute (per-minute, not just per-day).
  A match needs far more, so a naive run hits HTTP 429. Retries handle it:
  429 raises `_RateLimited`, which waits `rate_limit_backoff` (default 20 s,
  ×attempt) instead of the short `retry_backoff`.
- The Gemini endpoint also hangs on some requests (stuck in an SSL read,
  ~12% in a 25-request probe). With the old 180 s timeout × 3 tries, one
  decision could block for 9 minutes. Default timeout is now 60 s, and
  `MEIER_TIMEOUT` / `MEIER_RETRIES` (set to 30 / 6 in `run.sh`) trade a shorter
  wait for more attempts. A match then finishes in ~11 min on the free tier.
- The path `…/v1beta/openai/v1/chat/completions` (a doubled `/v1`) still
  answers 200; the base URL is not the problem when a call fails.

## Why every LLM call spawned a full OpenHands conversation (fixed 2026-11-17)

The agent-server's `/v1/chat/completions` is an OpenAI-compatible shim: it
starts a whole OpenHands conversation per request (model
`openhands/deepseek-v4.1-flash`, 500 iterations, terminal/editor/browser), with
the Meier prompt as `initial_message`. One call = one conversation. A match
made ~100 calls, so a single run created dozens of conversations (34 in
`/var/openhands/conversations`, clustered 16:18–16:26 UTC).

Root cause: `LLMConfig._from_provider_env()` read the Gemini key only from
the environment. `run.sh` exports `GEMINI_API_KEY` from
`/workspace/meier-secrets/gemini.key`, but any run started another way (the
CLI, a test, a hook) had no key in its environment. It then fell through to
the `openhands` provider, whose base URL is the local agent-server shim — and
every call became a conversation.

Fix (two steps): `_read_secret()` now reads the persistent key file
(`MEIER_SECRETS_DIR`, default `/workspace/meier-secrets`) for
`gemini.key`, so key selection is the same no matter how the process starts. Then the `openhands` fallback was deleted
entirely: without a key the client raises `LLMError` instead of starting a
conversation. Verified: a decision made with no key in the environment creates
zero new conversations, and the app reports `provider: gemini`.

The agent-server itself is still running — this change is about the app no
longer using it as an LLM backend.

## Quota strategy (free tier)

Measured limits for `gemini-3.1-flash-lite` on the free tier (a 429 response
states the exact value):

- RPM = 15 (`GenerateRequestsPerMinutePerProjectPerModel-FreeTier`). Quotas
  are per project, not per API key, so every client shares one budget.
- RPD and TPM are not shown without signing in to AI Studio. The free tier
  allows 500 requests/day per model for `gemini-3.1-flash-lite`, which is
  ~6 matches at ~80 calls each (see the top of this file).

We stay under the limit instead of only reacting to 429s:

- A shared `_RateLimiter` spaces calls to `60 / max_rpm × margin` seconds
  apart (`margin = 1.15`), so we target ~13 calls/min, not 15. The margin
  absorbs the sliding window; sitting exactly on the limit still trips a 429.
- `MEIER_MAX_RPM` sets the ceiling (default 15 for Gemini; `0` disables it).
- The limiter is keyed on `(max_rpm, margin)` and shared process-wide, so all
  agents in a match share one pacer.
- A 429 still raises `_RateLimited` and waits `rate_limit_backoff` (20 s), so
  an unexpected limit degrades gracefully rather than aborting the match.

A match of ~100 calls at ~13/min takes ~8 minutes of pacing, plus the model's
own latency. Lower `MEIER_MAX_RPM` if other projects share the same key.

## Statusraden i Matchserie visar bara matcher som spelas

`_MatchJob.live` fylls av `on_match_progress` och töms av `on_match_done`; båda
anropas från tråden som spelar matchen (`run_matches` i `meier/match.py`).
Rensningen får inte ligga i skrivloopen: den kan ligga dussintals matcher efter
en snabb serie. När rensningen låg där
listade parentesen i "X av Y matcher klara" alla färdiga men ännu oskrivna
matcher, så en serie på 100 matcher gav en mycket lång rad. Med rensningen i
speltråden står bara de matcher som faktiskt spelar där.

## Utfällbara avsnitt i Matchserie

Matcherlistan ligger först i fliken, ihopfälld, med rubriken "Matcher (antal)".
Den byggs först när den fälls upp (`loadMatchList` hämtar färsk lista då), för
hundra matcher med en händelselista i varje rad är dyrt att bygga och syns inte
när raden är stängd. Tabellerna i sammanställningen är också `<details>`, med
rubriken som `summary`, och de är ihopfällda från början — fliken ska visa
sifrorna, inte fem tabeller. `_foldOpen` minns vilka som är utfällda mellan
omritningarna, eftersom sammanställningen ritas om när en match blir klar.

Raderna per spelare i en match säger "utan titt" (inte "unseen"), samma ord som
kolumnen "Utan titt%" i tabellen.

## Bedömningen under vinsttabellen (meier/significance.py)

Under tabellen med vinster per spelare står en mening om skillnaden i antal
vinster mest ser ut som slump eller som spelstil. `win_difference()` räknar ett
chi-square goodness-of-fit-test mot att alla vinner lika ofta (`1 / antal
spelare`) och sätter en zon: `insufficient_data` under 3 matcher,
`likely_random` vid p >= 0,20, `uncertain` vid 0,05 <= p < 0,20 och
`likely_difference` under 0,05. Zonen blir ett CSS-klassnamn i
`renderMatchSummary`, så randen blir grå, grön, gul eller röd.

Texten säger aldrig att något är bevisat, bara "kan bero på" eller "pekar mot".
I den röda zonen står bara vad skillnaden betyder ("pekar ... rent statistiskt
på att deras olika spelstilar spelar roll"); vem som vann hur många står i
tabellen ovanför och upprepas inte i meningen.
Vid delad ledning räknas alla ledare upp i stället för att en pekas ut. p-värdet
finns i `summary["win_difference"]` men visas inte i gränssnittet — bedömningen
ska läsas som en helhet, inte som en siffra. Chi-square-fördelningen räknas för
hand (`chi2_sf`, ofullständig gamma) så att appen slipper scipy.

## Långa serier (1000 matcher)

Taket är `MAX_MATCHES = 2000` i `meier/web/app.py`. Utan språkmodell spelar 1000
matcher på några sekunder, och statistikfliken behöver många matcher för att
skilja spelstilar från slump.

Tre saker gör att en lång serie fungerar:

* `GET /api/matches/status?records=0` utelämnar matchlistan. Varje matchpost bär
  hela händelselistan, så 1000 matcher gav 33 MB per svar — och klienten pollar
  var tredje sekund. Utan listan är svaret några kilobyte.
* `GET /api/matches/list` ger en rad per match utan `events`. Händelserna hämtas
  per match när raden fälls upp (`/api/analysis/match`).
* Incheckningen sker en gång, när serien är klar (`_finish_check_in`), inte
  efter varje match. Se avsnittet om loggstorleken.

Läses serien tillbaka från fil efter en omstart cachas resultatet per
(namn, mtime, storlek) i `_file_status_cache`, så pollningen inte läser om en
fil på flera megabyte var tredje sekund.

Felmeddelandet i fliken gick förut ut som "Fel: [object Object]" när servern
svarade 422, eftersom `detail` då är en lista av valideringsfel. `errorText` i
`app.js` plockar ut `msg` ur listan, och klienten stoppar för stort antal innan
anropet skickas.

## Borttagning av loggar i Analys (2026-11-27)

Varje loggrad i Analys har två kryssrutor: den vänstra läser in loggen i
analysen (`/api/analysis/select`), den högra markerar för radering. De får
aldrig slås ihop. Raden är därför en `div` och inte en `label` — en `label` som
omsluter två kryssrutor växlar den första när man klickar på den andra, och då
kunde ett klick för att läsa in en logg råka markera den för borttagning.

`POST /api/analysis/delete` raderar filen på riktigt: `LogRepo.delete_logs`
kör `git rm`, committar och pushar, så loggen försvinner även från GitHub. En
lokal serie (som aldrig kom in i loggrepet) avlänkas bara från disk. Klienten
frågar en gång extra med `confirm()` och räknar upp loggarna med tid och antal
matcher, eftersom borttagningen inte går att ångra. Anropet vägras (409) om
serien som spelas just nu skriver till filen, och pekfilen `last-series.json`
släpps om det var serien Matchserie pekade på.

## Webbläsarverktyget accepterar confirm-dialoger (2026-11-28)

Klickar du på en knapp som öppnar `window.confirm` i den inbyggda
webbläsaren, så **godkänns dialogen automatiskt** (den avvisas inte). Det går
inte att avbryta därifrån. Följden blev att ett klick på en riktig "Ta bort" i
Analys-fliken raderade en lokal serie på riktigt. Testa därför destruktiva
knappar mot en tillfällig logg du själv har skapat, eller mot API:t med curl —
klicka aldrig på en rad du vill behålla.

## Borttagning i Analys: en knapp per rad (2026-11-28)

Första versionen hade en kryssruta "ta bort" per rad plus en gemensam knapp.
Det blev två klick och en mellanliggande markering att hålla reda på, så raden
har nu en egen liten knapp (`button.analysis-log-del`) som raderar just den
loggen via `POST /api/analysis/delete` med ett namn. Raden är fortfarande en
`div`: en `label` runt kryssrutan hade skickat knappklicket vidare till
kryssrutan och växlat inläsningen i stället. Resultatet av borttagningen skrivs
i statusraden `#analysisStatus` ovanför listan; serverns status om incheckning
och push visas där, så att ett push-fel syns.

## Logglistan i Analys sorteras på seriens tid (2026-11-28)

Listan sorterades på filens mtime, men en logg som hämtas med `git pull` får
mtime när den checkas ut — då hamnade en gammal serie över en ny. Nu sorterar
`logrepo.newest_first` på tidsstämpeln i filnamnet (`started_at`), samma tid som
etiketten visar, och faller tillbaka på mtime bara när namnet saknar stämpel
(t.ex. en serie som pågår). Samma funktion används av `LogRepo.list_logs`,
`_local_log_files` och den sammanslagna listan i `/api/analysis/logs`, så
incheckade och lokala serier blandas i en enda tidsordning med nyaste överst.

## Spelarnas motståndarbilder loggas per match (2026-11-27)

Läsningen fanns bara i sessionens vy (`Session._views`), så efter en serie fanns
ingen bild kvar. Nu sparas `reads` i varje matchpost: en rad per spelare
med en profil per motståndare (`call_rate`, `bluff_rate`,
`predictability`, `kind`, `confidence`, `source`).

* Byggaren ligger i `opponent_views` i `meier/session.py` och används av både
  sessionens vy (`with_text=True`) och matchprotokollet. Bilder med
  `source == "bordet"` hoppas över — de säger inget om motståndaren.
* Protokollet sparar bara talen. Klartexten räknas fram i `reads_with_text`
  (`meier/match.py`), som används av `match_detail`, så orden kan inte glida
  isär mellan loggen och vyn.
* `reads` står i `_LIST_OMIT` i `meier/web/app.py`: matchlistan ska förbi lätt,
  och bilderna hämtas per match när raden fälls upp. Detaljvyn ritar dem i en
  `readsBlock` ovanför omgångarna.
* Utan språkmodell sätter sekreteraren `kind = "okänd"`; etiketten är alltså
  bara en tolkning när LLM-läsaren svarar. Siffrorna och `source` finns i båda
  fallen.

## Bedömningen görs en gång per match (2026-11-26)

Spelarna bedömer motståndarna **när matchen är slut**, inte löpande. En människa
kan inte bedöma en motståndare efter ett påstående, och knappt efter en omgång;
man får lära känna sina motståndare över längre tid. Ändra inte tillbaka till en
bild som räknas om vid varje nytt bevis utan att väga in det.

* `OpponentReader.assess` räknar bilden. `OpponentReader.profile` läser bara upp
  den sparade bilden och räknar aldrig själv. `Session._finish` →
  `Session._assess_opponents` anropar `assess` en gång, när matchen tar slut.
* Bilderna sparas i `OpponentTracker.assessments` (läsare → motståndare →
  underlagets signatur + profil), inte i läsaren. Läsaren byggs om per match i
  `play_match`, men trackern är bordets minne och följer med i en serie.
* Under match 1 finns ingen bild: `_opponent_prior` faller då tillbaka på
  bordets nivå, precis som för en spelare som inte använder bilden. Det är meningen.
* Har underlaget inte ändrats sedan förra bedömningen står bilden kvar, så en
  utslagen motståndare inte köper ett nytt modellanrop varje match.
* Följden för protokollet: `read_snapshots` (bilden per rundbyte) är borta, och
  `read`-tabellen har ingen `stage`/`round` längre — en rad per läsare,
  motståndare och match. Lägg inte tillbaka en lägesbild per omgång utan att
  först ändra regeln ovan.

## Protokoll v3 och analysmaskineriet (2026-11-28)

Loggen och analysen gjordes om från grunden. Bakåtkompatibilitet släpptes med
flit: loggen är arbetsmaterial, inte en historik. Läs det här innan du ändrar
något i `protocol.py`, `tables.py`, `query.py` eller `analysis.py`.

### Formatet (`meier/protocol.py`)

* Varje match är ett JSON-objekt med `schema: "meier-match"` och `version: 3`.
  Fältet `format` finns inte längre, och `meier/legacy.py` är borttagen.
* Poster i en annan version hoppas över när de läses (`parse_jsonl_text`) och
  räknas som överhoppade. Detaljvyn gör samma sak (`_supported_records`), och
  `_count_lines` räknar bara igenkända poster — en gammal logg visas som
  0 matcher i listan i stället för att se läsbar ut.
* `compact()` tar bort `None` och tomma strängar i hela trädet, men behåller
  `False` och `0`. Det halverade filstorleken (76 → 48 MB för 1000 matcher) och
  gav plats åt de nya fälten. Läsare måste använda `.get()` överallt: en saknad
  nyckel betyder "inget".
* Nytt i posten: `mode` (`policy`/`llm`/`mixed`), `players_count`,
  `round_rows` (en rad per omgång, `rounds` är fortfarande antalet),
  `evidence` per läsning, samt
  beslutsunderlaget per regelspelardrag: `options` (`base` utan brus, `value`
  med), `belief`, `best_action`, `best_value`, `noise_cost`.
* Rundraderna **sparas** (de är få och gör loggen redo för en databas), medan
  åtgärdsraderna **härleds** ur händelserna i `tables.py`. Dubbla inte dem i
  loggen; filen växer snabbt (en serie på 1000 matcher är redan ~67 MB).
* Kontrollera storleken innan du lägger till något som växer per beslut:
  GitHub-gränsen är 100 MB per fil i loggrepet.

### Analystabellerna (`meier/tables.py`)

* Fem tabeller, en rad per sak: `match`, `player_match`, `action`, `round`,
  `read`. `TABLES` är både schemat, SQLite-ddl:en och datamodellen som
  analysmodellen får se — ändrar du en kolumn ändras allt tre på en gång.
  `tests/test_tables.py::test_columns_match_the_declared_schema` kräver att
  raderna har kolumnerna i deklarerad ordning (därför byggs omgång rader
  explicit i stället för med en dict-comprehension).
* `read` bär både skattningen och sanningen (`true_*`, `predictability_error`),
  annars går "bedömer spelarna varandra rätt" inte att svara på.
* `action` bär `ev_syna`/`ev_skicka`/`ev_sla` utvikta ur `options`. Det är den
  enda platsen där beslutsunderlaget blir frågebart.
* `write_sqlite` skriver om filen från grunden varje gång: exporten är en
  avbild, inte en källa. `python -m meier.export ... --sqlite fil` använder
  samma tabeller.

### Frågespråket (`meier/query.py`)

* En fråga är `{table, where, group, metrics, order, limit}`. Modellen skriver
  den, `run()` kör den. Inga mått räknas av modellen, och `QueryError` listar
  giltiga kolumner så att modellen kan rätta sig.
* `correlate` kräver `col` och `col2`. `share` räknar andelen sanna (eller lika
  med `value`). Tomma värden sorteras sist oavsett riktning.
* Håll kvar principen: en ny frågetyp ska vara en gruppering, inte en ny
  funktion i `analysis.py`.

### Analysflödet (`meier/analysis.py`)

* Steg 1: modellen får datamodellen + överblick och föreslår frågor. Steg 2:
  frågorna körs, resultaten skickas tillbaka, modellen svarar.
* En andra planeringsomgång körs **bara** när en fråga inte gick att köra, så
  att modellen kan rätta kolumnnamnet. Normalfallet är två modellanrop.
* Svaret bär `queries` med spec och resultat; gränssnittet visar dem under
  "Frågor mot materialet". Det är det som gör siffrorna kontrollerbara.
* `AnalysisStore` cachar tabellerna och översikten och invaliderar vid
  inläsning/borttagning. Bygg inte om tabellerna per fråga.

## Kvotraden i Matchserie (meier/quota.py)

Google redovisar aldrig återstående dygnskvot i något API, så appen räknar
sina egna anrop och visar en uppskattning i stället för en tom rad.

- `meier/quota.py` räknar ett anrop per lyckat LLM-svar, per modell och dygn,
  i `quota.json` under `MEIER_LOCAL_LOG_DIR` (eller `MEIER_QUOTA_FILE`).
  Räkningen får aldrig kasta vidare: en trasig kvotfil ska inte stoppa en match.
- Gränsen är `MEIER_DAILY_CALLS` (standard 500, fri nivå) och uppskattningen
  använder `MEIER_CALLS_PER_MATCH` (standard 80, uppmätt). Ändra den senare om
  matchlängden ändras, annars blir "matcher kvar" fel.
- Dygnskvoten fylls på vid midnatt i Stillahavstid (`America/Los_Angeles`), och
  det är den tiden som visas. När ett 429 säger att dygnstaket är nått sparas
  Googles egen väntetid (`Please retry in 5h38m11s`) och visas i stället.
- `GET /api/quota` ger `used`, `remaining`, `matches_left`, `reset_at`,
  `reset_in_seconds` och `exhausted_hint`. Fliken Matchserie visar raden,
  uppdaterar den varje minut, när fliken öppnas och när en serie tar slut.
- Siffrorna gäller den primära modellen, eftersom en serie avbryts när just
  dess tak tar slut. Reservmodellerna har egna tak men används bara vid 503.
- Räkningen ser bara den här appens anrop. Kör något annat mot samma projekt
  (AI Studio, en annan maskin) blir uppskattningen för optimistisk.

## Loggen delas i öppet och internt (2026-11-26)

- `describe_entry(entry)` i `meier/session.py` returnerar `(public, internal)`:
  raden en åskådare vid bordet kan skriva ned, och resten (tärningar, sant eller
  bluff, valet att titta, motiveringen). Servern äger etiketterna; `app.js`
  ritar bara upp dem, så orden inte kan glida isär mellan CLI och webb.
- Slaget är en egen rad: "David slår" med "(Slog ⚃⚁ 42)". Påståendet är en
  annan rad. `LogEntry.reroll` skiljer "slår" från "slår om".
- CSS: `.log-row.is-roll/.is-action/.is-life`, `.log-internal` (parentesen) och
  `.log-prev`. Rubriken på en loggrad ser likadan ut oavsett radtyp; bara
  liv-raden är röd, för den är matchens dom.

## Slutbedömningen i sessionen

- `Session._assessment()` fyller `to_dict()["assessment"]` när matchen är klar:
  en rad per spelare i spelordningen med `agent`, `role`, `reads`, `profiles`
  (samma `opponent_views` som serieloggen) och `note` för den som inte läser.
  Även den som saknar bild får en rad — annars ser det ut som att spelaren
  glömts bort i stället för att den spelar utan läsning.
- `app.js` ritar blocket sist i loggen och döljer den levande rutan
  "Motståndarbilder" när matchen är klar, så samma sak inte står två gånger.
- `OpponentProfile.describe()` hoppar över etiketten när `kind == "okänd"`; förut
  blev rubriken "Okänd:" med tomt innehåll.
- Bilden räknas om så fort nytt offentligt bevis tillkommit. Att låsa den under
  matchen är inte byggt.

## Spelarvalet (fliken Spelarna)

Fliken Spelarna (hette Rollerna) har en kryssruta per spelare. Valet gäller
hela simulatorn och ligger i processminnet:

- `GET /api/players` ger `{"active": [...], "all": [...], "min": 2}`.
  `PUT /api/players` med `{"roles": [...]}` sätter urvalet. Ordningen följer
  registret, okända nycklar ger 400 och färre än två avvisas.
- `GET /api/roles` märker varje roll med `active`, så frontend klarar sig med
  en hämtning vid start.
- När en serie startas rensar `clearMatchSummary()` i `app.js` hela fliken:
  sammanställning, tabeller, kvitto, nedladdningslänk och matcherlistan. Det
  som hör till den förra serien ska inte stå kvar under den nya. Laddas sidan
  om utan pågående serie står det i statusraden vilken serie som visas
  ("Senast spelade serie (fil): N matcher").
- `/api/session/new` och `/api/matches/run` använder urvalet när `roles`
  utelämnas; skickas `roles` gäller de. **Klienten skickar alltid `roles`**
  (`state.active`), och det är inte kosmetika: containern startar om, `_active`
  nollställs till standardbordet, men fliken som redan är öppen visar kvar
  användarens kryss. Utan `roles` i anropet spelade serien då standardbordet
  medan skärmen visade slumpspelare — kvittot avslöjade det, inte gränssnittet.
- Fliken Enskild spelare visar bara de aktiva spelarna.
- `app._active` (`ActivePlayers`) nollställs vid omstart, så
  `STANDARD_SPELARE` (axel, berit, cecilia, david, elsa, filip, görel, helge,
  inga) är med igen efter en container-vila. Det är avsiktligt: ett gammalt urval som plötsligt styr en
  serie är svårare att förstå än att välja om.
- Slumpspelarna (`slump1`–`slump4`) står i registret men är **inte** i
  standardurvalet. Ett bord på tretton spelare som default hade gjort varje serie
  dyrare och långsammare utan att någon bett om det.
- Simulatorn är fortfarande byggd för spelarna i registret. Att skala upp till
  godtyckligt antal profiler är ett eget steg, inte gjort här.

## Environment restarts wipe global packages

Dependencies are installed globally (no venv). After a container restart,
`python3 -m uvicorn` fails with "No module named uvicorn", and pip's scripts
land in `~/.local/bin` (not always on PATH).

Fix: run `./run.sh`. It checks imports, installs from `requirements.txt` if
anything is missing, then starts the server. Use `./run.sh --background` to
detach (log at `/tmp/meier_web.log`) and `./run.sh --check` to test only.
It also refuses to double-start if `/api/health` already answers on the port.

Manual fallback: `pip install -r requirements.txt`, then
`python3 -m uvicorn meier.web.app:app --host 0.0.0.0 --port 12000`.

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
| `README.md` | whoever runs and changes the code | install, CLI, API, config |
| `docs/regler/meier-regler.md` | anyone asking "is this a rule or a choice?" | the rules only – no code, no strategy, no modelling |
| `docs/om-meier-simulatorn.md` | a friend who just wants to understand | what it is, rules, players, how the machine is built |
| `docs/agent-model.md` | whoever tunes the model | formulas, calibration, measurements |
| `docs/regler/granskning.md` | anyone doubting the engine | rule-by-rule audit with measurements |
| `docs/begrepp.md` | whoever writes code, docs or prompts | the terms we use, and the words we do not |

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
and `FACE_WEIGHTS`. They caught real drift already: the README described roles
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
- A player's profile lives in four numbers (`caution`, `statistics_trust`,
  `unpredictability`, `opponent_profiling`), never in the player's name. Names are
  deliberately neutral: an evocative label makes
  the model play a caricature of the label instead of playing the game, and then
  you cannot tell whether it wins on tactics or on its name. The old roles
  (Ärlig-Adolf, Rackar-Rakel, …) were removed for this reason.
- `axel` has `uses_llm=False` on purpose. He is the LLM-free reference the
  others are measured against — not a bit-for-bit deterministic one, since his
  `unpredictability` still varies his play. Do not "upgrade" him.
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
- "Deterministic" means `unpredictability == 0`, not "no LLM". `axel` is the
  LLM-free reference, but his params carry `unpredictability = 0.2`, so his
  claims vary between runs by design. A test that compares two agents' claims must
  pass `AgentParams(unpredictability=0.0)`; otherwise it fails ~20 % of runs.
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

- `axel` carries `unpredictability = 0.2`, so `decide_full_lap` returns
  "unseen" about 10 % of the time. The text must not say he never declines to
  look. The tables only hold at `unpredictability = 0`.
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
`caution`, `statistics_trust`, `unpredictability`, `opponent_profiling`. On `OpponentProfile`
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

- In the Agent Canvas runtime the app talks straight to Gemini,
  not to the local agent-server. The old proxy path
  (`http://127.0.0.1:60000`, model `openhands_Default`, header
  `X-Session-API-Key`) is removed: every request there started an OpenHands
  conversation.
- Gemini free tier (verified 2026-11-15): the free tier allows ~10k
  requests/day, which covers ~94 matches (a match is ~106 calls / ~80k tokens).
  Model `gemini-2.5-flash` is closed to new users; use `gemini-3.1-flash-lite`
  (fast, generous quota, good enough for this decision problem) or
  `gemini-3.8-flash` (heavier, sometimes 503 under load). Set the key in
  `GEMINI_API_KEY` to activate. Free-tier prompts may be used by Google to
  improve their models — fine for a dice game, but not for anything sensitive.
  The key lives outside the repo at `/workspace/meier-secrets/gemini.key`
  (mode 600), which `run.sh` reads. `/workspace` is a persistent volume;
  `/home` and `/tmp` are wiped on restart.
- A Gemini flash model answers `503 UNAVAILABLE` ("currently experiencing high
  demand") in bursts that last minutes. The client retries the same model
  three times, then raises `LLMError`. `MEIER_FALLBACK_MODELS`
  (comma-separated, set in `run.sh`) makes `LLMClient` try the next model
  instead. A 503 raises `_Overloaded`, which is deliberately *not* `_Transient`,
  so no retry is wasted on a model that is down. The model that last answered
  goes first in the chain, so the switch is paid once, not on every decision.
- **There is no `BasePolicy` fallback for an LLM player.** When the client
  gives up, `StrategicAgent._ask` raises `LLMError` and the match aborts. Three
  attempts are made per decision (`DECISION_ATTEMPTS`); a transport error
  aborts at once, because the client already retried with backoff. The match
  must not continue on a rule engine while claiming to measure the model.
  `make_player` refuses to build an LLM role without a client, so the silent
  path is closed at construction too. `make_rule_player` (and `--no-llm`) is
  the explicit way to play a rule engine.
- Never print the session API key. Read it from the process env if needed.
- The web app is served on port 12000 in this environment.
- `/api/health` svarar alltid 200 när appen lever: `{"status":"ok","llm":true,
  "provider":…, "model":…}` med nyckel, annars `llm:false` och `null`. run.sh,
  SessionStart-kroken och Canvas-panelen använder svaret som "appen kör"-signal;
  en 500 vid saknad nyckel fick dem att starta om en frisk app.
- Long runs / sandbox lifetime: the runtime pauses an idle environment
  (`OH_RUNTIME_IDLE_TIMEOUT_SECONDS`, 1200s = 20 min in Canvas). Only activity in
  the conversation resets the timer — `idle_time` in `GET /server_info`, measured
  2026-11-26: the app's LLM calls and the client's 3s status polling do **not**
  count. A series running while nobody writes in the chat is therefore killed
  mid-match (2026-11-26: two of five matches finished, then the sandbox stopped).
  A match series runs in a background thread, so closing the tab does not stop
  it, and finished matches are committed as they complete — a pause mid-series
  does not lose finished games. Keep long series under the idle window (a match
  with LLM takes 8–11 min) or stay in the conversation while it runs. A series
  longer than the window needs the CLI on your own machine with a real
  `GEMINI_API_KEY`; inside the sandbox the process dies with the container.
- The analysis tab keeps loaded protocols in memory (`web.app._store`),
  so they are lost on restart. Tests clear the store to stay isolated.
- Git remote: `https://github.com/aieuren/mejer-simulator.git` (branch `main`).
  The game was renamed Mejer → Meier everywhere in the code, but the GitHub
  repo still carries the old name: renaming it needs `administration:write`,
  which `$GITHUB_PUSH_TOKEN` does not have (it has `push`/`admin` on the repo
  itself but the rename endpoint returned 403). Rename it by hand in the GitHub
  UI to `meier-simulator`; the log repo is already `meier-simulator-logs`.
  `git push` needs auth: a repo-local `credential.helper` reads
  `$GITHUB_PUSH_TOKEN` (not stored on disk), since `$GITHUB_TOKEN` lacks write
  access to this repo. The variable is only exported when its name appears in
  the command, so run `GITHUB_PUSH_TOKEN="$GITHUB_PUSH_TOKEN" git push …`.
  Gotcha (2026-11-15): a *global* helper (`credential.https://github.com.helper`
  → `~/.openhands/git-credential-helper`) is also configured and returns a
  different 40-char token with no write access. Git tries both in order, so the
  wrong one can win and the push fails with `403 Write access to repository not
  granted` even though `$GITHUB_PUSH_TOKEN` has `push`. The repo-local config now
  clears the list first (`credential.helper ""` then the push-token helper), so
  `GITHUB_PUSH_TOKEN="$GITHUB_PUSH_TOKEN" git push origin main` works. The
  variable name must appear in the command — otherwise the secret is not
  exported and the helper sends an empty password, which fails with
  `Invalid username or token`. If the 403 returns, run
  `git config --local --unset-all credential.helper` and re-add
  `""` + the `!f() { echo username=x-access-token; echo password=$GITHUB_PUSH_TOKEN; }; f`
  entry. As a fallback, `git push
  "https://x-access-token:${GITHUB_PUSH_TOKEN}@github.com/aieuren/meier-simulator.git" main`
  bypasses the helper entirely.
  Gotcha (2026-11-18): putting `$GITHUB_TOKEN` in the remote URL also fails
  (403) — that token has read-only access here. Push must go through
  `GITHUB_PUSH_TOKEN`. Don't rewrite the remote; just run
  `GITHUB_PUSH_TOKEN="$GITHUB_PUSH_TOKEN" git push origin main` and let the
  repo-local credential helper inject it.
  Gotcha (2026-11-08): a token baked into the remote URL *shadows* the
  credential helper — git uses the URL credentials and never asks the helper.
  Symptom: `Invalid username or token` or `403` even though `GITHUB_PUSH_TOKEN`
  is fine. Fix: `git remote set-url origin https://github.com/aieuren/meier-simulator.git`
  (no credentials in the URL), then push and let the helper inject the token.
  Update (2026-11-27): the push token now lives on disk at
  `/workspace/meier-secrets/github.token` (mode 600, same idea as
  `logs.token`), and `~/.gitconfig` reads it:
  `credential.https://github.com.helper = "!f() { echo \"username=x-access-token\";
  echo \"password=$(cat /workspace/meier-secrets/github.token)\"; }; f"`.
  With that in place plain `git push` works and no `GITHUB_PUSH_TOKEN` export is
  needed (the variable is not set in this sandbox any more). Verify with
  `git ls-remote origin`.
  Gotcha (2026-11-27): `~/.gitconfig` lives on the overlay filesystem and is
  wiped when the container restarts, so the helper has to be re-added in a new
  session — one line:
  `git config --global --add credential.https://github.com.helper "" && git config --global --add credential.https://github.com.helper '!f() { echo "username=x-access-token"; echo "password=$(cat /workspace/meier-secrets/github.token)"; }; f'`.
  The token file itself is in `/workspace`, so it survives.
  Gotcha (2026-11-27): `gh auth setup-git` overwrites the helper with
  `gh auth git-credential`, which uses `$GITHUB_TOKEN` — a token with read-only
  access to this repo. Every push then fails with
  `403 Permission to aieuren/meier-simulator.git denied to aieuren`, and the same
  goes for `POST /repos/.../pulls` and the `create_pr` tool ("Resource not
  accessible by integration"). Do not run `gh auth setup-git` here; if it has
  been run, clear the list and re-add the file-reading helper above.
  The same read-only result comes from `~/.openhands/git-credential-helper`
  (the global helper that exchanges `~/.openhands/git-credentials/github.token`),
  so it must not win the lookup.
  Opening the pull request: with `$GITHUB_TOKEN` read-only, `create_pr` returns
  403. Use the API with the file token instead:
  `curl -X POST -H "Authorization: Bearer $(cat /workspace/meier-secrets/github.token)" .../pulls`.
- The user has delegated version control: from now on, commit and push to
  `main` yourself when the work is green and complete — no need to ask first.
- The variable is spelled `GITHUB_PUSH_TOKEN`. Typos like `GITHUB_PUSH_TKEN` or
  `GITHUB_TKEN` expand to an empty string, which fails with
  `Invalid username or token`. Check `env | grep PUSH` if a push is refused.
- Secrets for this conversation live in the agent-server, not the shell:
  `GET/PUT /api/settings/secrets[/{name}]` manages them, and
  `POST /api/conversations/{id}/secrets` attaches one to a running conversation.
  A secret added mid-conversation is not injected until it is attached this way.
  Names must be valid shell identifiers (letters, digits, underscore) — a hyphen
  makes the value unusable as an environment variable.

## Autostart efter container-vila (self-service)

Adressen till appen utifrån: `https://work-1-ahyxnirhxezwpjrb.prod-runtime.all-hands.dev/`
(port 12000). Reserv: samma värdnamn med `work-2` (port 12001), som bara används
när en testinstans startas vid sidan om. Värdnamnet har en slumpdel per sandlåda,
så det står också i konversationens miljöinformation. Snabbkoll:
`curl -s https://work-1-.../api/health`.

Sandlådan stängs av efter 20 minuters inaktivitet
(`OH_RUNTIME_IDLE_TIMEOUT_SECONDS=1200`). Vid nästa besök startar containern om,
men webbappen gör det inte — och den installeras under `~/.openhands`, som
ligger på overlay-filsystemet och nollställs. Bara `/workspace` är beständigt
(ext4).

Lösningen är en SessionStart-krok i repot: `.openhands/hooks.json` +
`.openhands/hooks/start_meier.sh`. Den gör två saker: installerar om
Canvas-panelen och startar webbappen om den inte kör. Båda behövs, eftersom
både panelregistret och appen bor i miljöer som nollställs.

Varför just den här vägen fungerar (verifierat 2026-11-17):

- Agent-servern stödjer hook-typerna `pre_tool_use`, `post_tool_use`,
  `user_prompt_submit`, `session_start`, `session_end`, `stop`
  (`HookConfig` i `/openapi.json`).
- En projekt-lokal `.openhands/hooks.json` läses inte automatiskt när en
  konversation skapas direkt mot API:t (testat: `hook_config: null`, ingen
  `HookExecutionEvent`).
- Men Agent Canvas läser den: `hooks-service` i Canvas-frontenden anropar
  `POST /api/hooks` med arbetsmappen och skickar svaret vidare som
  `hook_config` i `StartConversationRequest` (`agent-server-adapter`:
  `o.hook_config ? s.hook_config = o.hook_config : e.workspaceHookConfig && …`).
  Kedjan är alltså: `.openhands/hooks.json` → Canvas → `hook_config` → körs.
- Fälten `load_project_hooks` och `load_user_hooks` finns på `/api/hooks` men
  defaultar bara till sant för den *explicita* hämtningen; en ren
  `POST /api/conversations` utan `hook_config` kör inga krokar.

Kroken är idempotent: den kollar `/api/health` först och gör inget om appen
redan svarar. Den återanvänder `run.sh --background`, som redan löser
Gemini-nyckeln från `/workspace/meier-secrets/gemini.key` och installerar
saknade paket. Logg: `/workspace/meier-logs/start-hook.log`.

Fullt verifierat skarpt: panel avinstallerad + app nere (`HTTP 000`) →
konversation skapad med `hook_config` → panel återinstallerad (`enabled=true`)
och app uppe (`HTTP 200`), `HookExecutionEvent` i loggen. Kroken körs också vid
återupptagning av en befintlig konversation (`POST /api/conversations/{id}/run`).

### Vad som INTE startar appen (utrett 2026-11-17)

Allt nedan är testat och fungerar inte som autostart vid containerstart.
Listan finns för att slippa upprepa felsökningen.

- SessionStart-kroken kör inte vid kallstart. Den kräver att en konversation
  skapas *med* `hook_config`. Att bara öppna en konversation (`GET
  /api/conversations/{id}`, som Canvas gör) kör den inte — testat: appen förblev
  `HTTP 000`.
- Ingen startkrok i agent-servern. `openhands-agent-server --help` visar
  bara `--host/--port/--reload/--import-modules/--extra-python-path`. Inga
  träffar på `OH_STARTUP`, `startup_command`, `runtime_services`, `prestart`,
  `boot_command` i binären.
- `POST …/runtime/reprovision` svarar `200 {"runtime_status":"available"}`
  men startar inte appen.
- `.openhands/setup.sh` körs inte — varken vid kallstart eller reprovision.
- App-backend (`backend` i manifestet) är fel verktyg. Servern har
  `canvas_app_backend_enable_lifecycle_v1` och endpoints
  `/api/canvas-extensions/installed/{name}/backend/{prepare,start,stop,logs}`,
  och docsen säger "Agent Canvas starts the app through the server lifecycle
  automatically". Men en backend är en nedladdad binär (`.tar.gz` med
  `sha256`, `argv`), avsedd för appar som *äger* sin tjänst. Meier är redan en
  Python-app som körs via `run.sh`; att paketera om den som binär artifact vore
  ett stort ingrepp för samma resultat som panelens auto-start ger.
- Idle-timern ska inte manipuleras. `GET /server_info` visar `idle_time`, och
  det är "the exact signal runtime-api polls to decide when a sandbox is idle
  enough to pause/reap" (officiell cookbook). Ett bash-anrop via API:et
  nollställer timern — men att polla för att hålla sandlådan vaken kringgår
  plattformens design och görs inte.

Det som faktiskt löser användarens önskan: panelens auto-start (se
"Startpanelen i Agent Canvas" ovan). Laddar Canvas den aktiverade panelen kör
`activate()` en health-koll och startar appen om den är nere.

## Startpanelen i Agent Canvas (self-service)

The user wanted a way to start the web app without asking the agent. The answer
is a Canvas app at `canvas-app/`: a page in the Canvas UI with Start/Stop/Refresh
buttons. It calls the agent-server bash endpoint through
`host.agentServer.request`, so Canvas handles auth and no secret lives in the
app code. No own server is needed.

- Install/update: `./canvas-app/install.sh` (uses `SESSION_API_KEY` from
  `/proc/1/environ`). Install leaves the app disabled; the script enables it too.
- The panel self-starts on activate. Canvas calls `activate(host)` whenever it
  loads the enabled app, and the panel then runs `CMD_ENSURE_START`: a health
  probe that exits early when the app answers and otherwise runs the full
  `CMD_START`. So after a container wake, simply loading Canvas brings the app
  back without opening the panel or pressing anything. The health-first check is
  what keeps it safe — a plain `CMD_START` would kill and restart a live match on
  every page load.
- The panel lives in the agent-server home (`~/.openhands/canvas-extensions/`),
  which is not a persistent volume. Re-run `install.sh` after a restart.
- The bash endpoint's shell does have `RUNTIME_URL`, so the panel can show
  the public web address.
- Gotcha: `pkill -f 'uvicorn …'` kills its own shell because the pattern matches
  the command line. Use the bracket trick `pkill -f '[u]vicorn meier.web.app'`.
- Gotcha: `pkill` returns at once, but the dying server still answers health
  checks for about a second. Pressing Stop then Start therefore made `run.sh`
  see a live port, skip the start, and leave nothing running. The panel's Start
  now stops, waits for the port to go quiet, and only then calls `run.sh`.
- Install from Git works only for a public repo. The server fetches the
  source without credentials, so a private repo fails with "Failed to fetch
  extension from github:…". Install is pinned to the commit it resolved; push a
  fix, then reinstall to move the pin.
- Gotcha: Agent Canvas is a separate frontend mounted at `/canvas`. The root
  app (`app.all-hands.dev/`) has no `/extensions/…` route and no sidebar entry
  for App pages, so a page URL without the prefix looks like a 404 even though
  the install is fine. Both are SPAs that answer 200 for any path, so a 200
  proves nothing — check the route manifest instead. Correct URLs:
  - Panel: `/canvas/extensions/meier-startpanel/meier-start`
  - Apps manager: `/canvas/customize` → Apps (also `/canvas/apps`)
- `nav_label` in the page manifest is dropped by the agent server; the sidebar
  falls back to the page `title`. Setting `nav_label` has no effect.
- Gotcha (the real reason the panel "disappears"): the installed-app registry
  lives in the agent-server home (`~/.openhands/canvas-extensions/`), which is on
  the ephemeral overlay filesystem, not on the persistent `/workspace` ext4
  volume. A container restart wipes it, so `GET /api/canvas-extensions/installed`
  returns `[]` and the Canvas sidebar entry is gone. The SessionStart hook above
  reinstalls the panel on every new session, so this now heals itself; to do it
  by hand, run `./canvas-app/install.sh`.
- The Canvas UI is hard-locked to OpenHands Cloud: its HTML sets
  `window.__AGENT_CANVAS_LOCK_TO_CLOUD__="https://app.all-hands.dev"` and
  `__AGENT_CANVAS_BASE_PATH__="/canvas"`. Apps are only available with a
  local backend — the official docs state "Apps … are currently available
  with supported local backends. They are not available when an OpenHands Cloud
  backend is active." So the sidebar entry depends on the active backend being
  this sandbox's agent server, and on the panel being installed there.
- The user-visible error "Not available / This app is disabled, missing, or does
  not provide this page" means the backend has no such app installed. It is
  not the same as the plain 502 "Bad Gateway" you get from the public web
  URL when the Meier app itself is down — that is a separate, expected condition
  the SessionStart hook fixes.

## Slumpspelarna (2026-12-10)

Fyra platser vid bordet där profilen inte är bestämd i förväg.

- `profiler/slump1.yaml`–`slump4.yaml` har `slump: true`. Talen i filen är en
  mall; `meier/slump.py` drar de fyra talen jämnt mellan 0 och 1 (två
  decimaler) och väljer en taktik ur `taktiker/` med samma sannolikhet.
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

## En logg över 100 MB går inte att pusha

Ett protokoll på 1000 matcher blev 115 MB. GitHub avvisar filer över 100 MB,
och varje ny match försökte ladda upp hela filen igen. Nu kontrollerar
`LogRepo._oversized()` (mot `MAX_PUSH_BYTES`, 95 MB) de väntande commitsen före
push och hoppar över med en förklaring i `push_status`.

Filen ligger kvar i klonen och i `/workspace/meier-logs`. Den blockerar fler
pushar tills den tas bort ur historiken, så en serie över ~800 matcher bör
delas eller köras med `MEIER_LOGS_PUSH=0`.

## Match logs are checked into a separate GitHub repo

Long series used to be lost: the protocol was written to `/tmp/meier_matches.jsonl`,
which a container restart wipes. Now a series can be committed and pushed to a
separate log repo after every finished match.

- Module: `meier/logrepo.py` (`LogRepo`, `series_filename`, `series_label`,
  `push_enabled`). One file per series: `<YYYY-MM-DD-HHMMSS>.jsonl`
  (seconds, so two runs cannot collide and truncate each other). Older series
  still carry the `meier-matcher-` prefix; both names parse.
  `series_label` turns the filename into a readable Swedish label
  ("12 november 2026, 02:46:13") used by the analysis tab and `list_logs`.
- Log repo: `aieuren/meier-simulator-logs` (private), clone at
  `/workspace/meier-logs` — deliberately outside the code repo, so the two
  are not nested git repos. `MEIER_LOGS_DIR` overrides the path.
- Token: `/workspace/meier-secrets/logs.token` (mode 600), read by a git
  credential-helper passed via `-c`, so the value never lands on the command
  line (it would otherwise show up in `ps`). Fine-grained PAT with only
  Contents: Read and write on the log repo. `MEIER_LOGS_PUSH=0` disables push.
- Wire-up: `web/app.py` `_MatchJob`. Each record is appended and
  then `commit_and_push` runs; `push_status` reports the outcome.
  A push failure is caught and returned as a string — it must never kill a run.
- Check-in is **always on**. The checkbox in the UI is gone (2026-11-25), and
  `MatchRequest.check_in` no longer controls anything: it stays in the model so
  an old client that sends `check_in=false` still gets its series checked in.
  Series belong in git, not only on disk.
- Local fallback: when the repo cannot be reached or `MEIER_LOGS_PUSH=0`
  is set, the series is written to `MEIER_LOCAL_LOG_DIR` (default
  `/workspace/meier-runs`), read at call time by `_local_log_dir()`. That
  directory is deliberately **outside** the clone at `/workspace/meier-logs`.
  `push_status` says where the file went ("Serien sparas lokalt i …").
- `MEIER_LOGS_PUSH=0` still really disables check-in. It is now an
  emergency brake for tests and for a broken remote, not a choice in the UI.
  `_open_log` checks `logrepo.push_enabled()` first.
- **Credential-helper gotcha (root cause of the 403s, 2026-11-25).** The
  token in `logs.token` was fine all along. OpenHands installs a global
  `credential.https://github.com.helper` in `~/.gitconfig`, and git **appends**
  helpers to that list. The app's own helper therefore came last, the global
  one answered first with a token that lacks access to the log repo, and every
  push failed with `Write access to repository not granted` (403). Fix in
  `LogRepo._credential_config`: emit `credential.helper=` (empty) before the
  real helper, which resets the list. Verified: a full series pushed and the
  remote HEAD moved.
- **Test leakage (2026-11-25).** While push was broken, tests that ran series
  wrote to the **real** log repo without anyone noticing. Once push worked, two
  invented series went out on the remote. Fixed in `tests/conftest.py`: an
  autouse fixture points `MEIER_LOGS_DIR`, `MEIER_LOCAL_LOG_DIR` and
  `MEIER_LOGS_TOKEN_FILE` at `tmp_path` and sets `MEIER_LOGS_PUSH=0`. Tests
  that probe check-in override these themselves. After a suite run, confirm
  `git -C /workspace/meier-logs rev-parse HEAD` is unchanged.
- **Restart recovery.** `_current_match_file` lives in memory, so a restart
  used to make `/api/matches/status` return 404 and the UI claim the series was
  lost. Now `_MatchJob._open_log` writes `last-series.json` in
  `MEIER_LOCAL_LOG_DIR`, and `_match_file()` / `_status_from_file()` read it
  back. Status, download and summary keep working after a restart, and the
  response carries `restored: true`.
- **Local series in the analysis tab.** `/api/analysis/logs` lists the log repo
  **and** `MEIER_LOCAL_LOG_DIR`, with `local: true` on the latter. Marked
  `· local` in the UI. `_count_lines` counts only successful records, so a
  series where every match fell on a 503 does not look played.
- A series can sit at `done: 0` for 15+ minutes with no error and a 0-byte file.
  Nothing is wrong with the code: the record is written only when a match
  *finishes*, and a match is ~100 LLM calls. `MEIER_MAX_RPM` (default 15) is a
  shared limiter across all worker threads, so 5 parallel matches queue on the
  same budget. Worse, a 503 burst makes every decision burn its retries. Check
  progress with a direct client call before blaming the app:
  `LLMClient(LLMConfig.from_env()).complete("Kort.","Hej.")`. If that raises
  503, wait — a run started during a burst will look hung.
- There is no stop endpoint. To abort a running series, kill the uvicorn PID
  (`ps aux | grep "uvicorn meier"`), then remove the partial file from the
  clone and `git reset --hard` there. A partial series is still a valid JSONL
  up to the last complete match.
- `_current_match_file` (module global) holds the file for the latest series;
  `/api/matches/download|summary` read it.
- Gotcha: `git -c key=value` must be passed as two argv items before the
  subcommand. `["-c", "user.name=Meier Bot"]` works; `["-cuser.name=Meier Bot"]`
  fails with "unknown option".
- Tests use a local bare repo via `MEIER_LOGS_REMOTE_URL` — no network, no real
  token. See `tests/test_logrepo.py` and the check-in tests in
  `tests/test_web_matches.py`.

## The machine: four players, one policy core (roster)

The roster was rebuilt. The old roles (`arling`/`trygg`/`kalkyl`/`rackar`) are
gone — replaced by four neutral-named players in `meier/agents/roster.py`:

| Key | Name | Risk | Press | Reading | LLM |
|---|---|---:|---:|---:|---|
| `axel` | Axel | 0.50 | 0.50 | 0.00 | no (BASE) |
| `berit` | Berit | 0.25 | 0.25 | 0.15 | yes |
| `cecilia` | Cecilia | 0.50 | 0.45 | 0.50 | yes |
| `david` | David | 0.65 | 0.60 | 0.35 | yes |

- Names are neutral on purpose. A value-laden label ("Rackar-Rakel") tells
  the model who to *be*, so it plays a caricature and you cannot tell whether a
  profile wins on its tactics or its label. The profile lives in the params.
- Axel is BASE — deterministic, non-reading, no LLM. He is the fixed
  measuring stick the others are compared against. He is allowed to lose often.
- The LLM owns the move (changed 2026-11-18). `StrategicAgent`
  (`meier/agents/strategic.py`) asks the model which move to make and accepts
  any legal answer. It does not pick the move for the model.
  - `meier/legality.py` owns the rules: it enumerates the legal claims,
    responses and forced choices for a position, and rejects everything else.
    A player can never break the rules, whatever the model says.
  - `meier/agents/profile_text.py` turns `caution`/`statistics_trust`/
    `unpredictability`/`opponent_profiling` into prose
    for the prompt. The params describe a human to play as; they are no longer
    fed into a formula that computes the move.
  - An illegal or unparseable answer is retried up to `DECISION_ATTEMPTS`
    (three) times, each naming the error. After that the agent raises
    `LLMError` and the match aborts. There is no `BasePolicy` fallback: a
    silent fallback would look like a model move. The web API turns the error
    into HTTP 502 with the reason.
- Why it changed. The old design computed the move in `BasePolicy` and left
  only the line to the LLM. Every player then played the same algorithm with
  different constants: `berit` always claim 43 and `david` always 64 when
  bluffing, regardless of the dice. The old `press` parameter drove a claim
  choice the model never saw. The params are now material for simulating a real
  player, and judging what the players do is the user's job, not the machine's.
- No more silent rewriting. `decide_claim` now takes `previous_claim` and
  chooses among the legal claims directly. Before, it chose as if the table were
  empty and the engine rewrote 47.9 % of claims (805/1680) without a trace.
  That is now 0 %, guarded by
  `tests/test_legality.py::test_policy_never_silently_rewrites_the_claim`.
- `slå` is not legal against Meier. `legality.response_actions` drops it
  when no higher claim exists. A real LLM match crashed here before the fix,
  because the player chose `slå` and the engine asked for a claim above the
  highest one that exists. Guarded by
  `::test_shaking_is_not_offered_against_meier`.
- Secretary vs reader. `OpponentTracker` (`meier/opponents.py`) is the
  secretary: it *records* public play in numbers (claims, reveals, bluffs, calls,
  passes) and never interprets. `OpponentReader` is the reader: the LLM decides
  alone what the numbers mean. The reader is fed only
  `tracker.evidence(player)` — never the session log — so it cannot see hidden
  dice. Ask "who judges?" and the answer is: the LLM. The secretary only writes.
- `OpponentProfile` has `call_rate`, `bluff_rate`, `bluff_by_band`, `guessed`,
  `predictability`, `kind`, `call_confidence`, `bluff_confidence`, `source`.
  `source` is `"llm"`, `"statistik"` (fallback without LLM) or `"bordet"` (no
  data). `call_rate` and `bluff_rate` are **absolute**: the player's own share of
  calls and of revealed bluffs. Unknown is `None` (dropped from the log), never 0
  and never 0.5 — a missing value must not look like an observation. Numbers are
  clamped to 0–1; junk becomes `None` (`_optional_clamp`), except the two
  confidences, which fall back to 0.5.
- Confidence is counted **per field and per player**, not from the table.
  `bluff_confidence(player)` = weighted reveals *about her* / (that + 6), and
  `call_confidence(player)` = her decisions / (that + 6). The reader takes
  `min(llm_confidence, own strength)` for each field. `evidence_strength()`
  (board-wide `reveals / (reveals + 3)`) still exists and describes the table, but
  no longer caps anything — it used to, and then a player with two reveals got the
  same confidence as one with sixty. The same weight `n / (n + 6)` is what partial
  pooling gives her own rate, so "how much I know" and "how far her number may
  move the belief" cannot drift apart.
- Band-wise estimation. A single claim level gets one or two reveals per player,
  far too few for its own number, so levels are grouped into four bands **by rank**
  (`level_band`, `LEVEL_BANDS`; 21 is the highest claim, 31 the lowest — the
  printed numbers say nothing). `player_bluff_rate(player, claim)` pools her band
  count against `band_bluff_rate(claim)` with weight `n / (n + POOL_STRENGTH)`,
  and `band_bluff_rate` in turn pools the table's band count against the dice.
  With no reveals in the band her rate *is* the table's, so the ratio is exactly
  1.0. `bluff_factor(profile, claim=...)` uses `profile.bluff_by_band` when the
  band is there and does **not** damp again by confidence: pooling already did
  that, and damping twice would count the sample twice. Without a band it falls
  back to the global rate, damped by `bluff_confidence`.
- Plain-language view. `OpponentProfile.describe()` renders the numbers as a
  sentence with the percentages in parentheses (e.g. *"Försiktig: bluffar nästan
  aldrig, synar nästan aldrig och är mycket förutsägbar (bluff 10 %, syn 20 %,
  förutsägbarhet 90 %; gott underlag)."*). `describe_params()` does the same for a
  player's own known character in the roster list. Presentation only — never an
  input to a decision. The web app shows each agent's picture of the others in
  the game tab, fed by `Session._views()` (which drops `source == "bordet"`
  entries so only pictures with evidence are shown).
- The profile is cached per opponent and recomputed only when new evidence
  becomes public (a reveal). So a match makes a handful of reader calls per
  opponent, not one per decision.
- Absolute in the picture, relative in the decision. The profile stores the
  player's own rate; `bluff_factor` divides it by the table's rate for the same
  band (`band_bluff_rate`) — or, without a band, by `table_bluff_rate()` — so the
  factor stays around 1.0. The agent's own `opponent_profiling` scales how much of the signal it
  wants. This preserves the `reading = 0 → exact bordets nivåtro` invariant.
  Feeding an absolute rate straight into `P(win | claim)` would make the agent
  call claims that are almost always true — that trap is why the ratio exists.
- `call_rate` no longer reaches the claim. `call_factor` still maps it to a
  factor around 1.0 (now divided by `table_call_rate()`), but the only consumer was
  the removed bluff branch. `opponent_factor` is gone from `decide_claim`, and
  `_call_factor` is gone from `StrategicAgent`. If you wire it back in, the claim
  must stop being a pure "say the dice" rule — decide that on purpose.
  `bluff_rate` adjusts belief about a claim (`_opponent_prior`),
  `call_rate` adjusts the chance of being called (`_p_called`) — different
  terms, both live.
- `call_ratio()` divides the player's call rate by `table_call_rate()` (the
  table's own calls / decisions, `START_CALL_RATE` before any decision), so ratio
  1.0 = "calls as much as this table does". The LLM summary states the reference
  point, so the model does not read 25 % as "never calls".
- Evaluation runs without LLM. `play_match(..., decide_with_llm=False,
  read_with_llm=False)` and `cli match --no-llm` give a deterministic match: the
  reader falls back to the secretary's arithmetic. Fast (milliseconds vs
  minutes). The two switches are independent: `decide_with_llm=False` keeps the
  rule engine on the decisions while the model still reads, and
  `read_with_llm=False` does the opposite. `make_players()` always replaces the
  reader for reading players, so a model-driven player can still get an
  arithmetic reader (`OpponentReader(llm=None)`), which is what makes
  `read_with_llm=False` mean "count the picture" and not "keep the same reader".
- `run_matches` hands one `OpponentTracker` to every match in the series, so the
  table remembers between matches. `play_match` sets `memory: true` on every
  `GameRecord`; the field stays in the protocol so older logs, where a series
  could start each match on a fresh table, keep their meaning. `_new_agents_no_llm` is still
  the seam tests patch for the both-switches-off path.
- The opponent model is now wired into the engine. `Session.tracker` feeds
  the shared `OpponentTracker` as events become public; `make_players()` gives
  every reading player the same tracker (one shared view of the table).
- The profile's `minne` sets how far back the picture reads: an integer is the
  number of recent reveals per opponent, an omitted key means the whole series
  (today's behaviour). It moved from the tactic to the profile on 2026-11-26
  together with `förutseende`; `taktiker/färskt.yaml` went away with it, because
  it was `oberäknelig` plus a memory and nothing else. The reader does not shorten the table — it reads through
  `OpponentTracker.windowed(minne)`, a view whose `stats` hold only the last
  reveals, and always writes the assessment on the real tracker. `windowed(None)`
  returns the tracker itself, so the default path costs nothing. The window
  covers *reveals* only: claims, answers and call outcomes stay cumulative,
  because they are the table's public count, not a reading of honesty. Do not
  turn this into a "recency" weight — a window is not an ordering, and ordering
  is still an open idea in `docs/att-gora.md`.
- Monkeypatch seam: `play_match` builds agents through `match._new_agents` (any
  switch on) or `match._new_agents_no_llm` (both off). Tests patch `_new_agents`
  and `_new_agents_no_llm`. `tests/test_analysis.py` patches `_new_agents` in an
  autouse fixture — a module-level assignment leaked into every later module
  before that.
- Provider: Gemini only, via `GEMINI_API_KEY` or
  `$MEIER_SECRETS_DIR/gemini.key`. `LLMConfig.from_env()` raises `LLMError`
  without a key. `/api/health` reports the model in use, so check it before a
  long series.
- The Gemini proxy hits a 429 quota. When it does, `LLMError` surfaces after
  three retries and a full LLM round can hang for many minutes. Do not use a live
  session to verify model wiring while the quota is exhausted — a session-level
  check needs dozens of calls. Verify the mechanism with a fake LLM instead:
  `tests/test_reader.py` has a `FakeLLM` that returns fixed JSON, and an
  end-to-end `Session` with a fake client shows the confidence curve in seconds.
  Check quota first with a one-shot `LLMClient().complete("Svara kort.", "hej")`.

### Running an evaluation

```bash
# Fast, deterministic self-play (no LLM) — the default for measurement
python3 -m meier.cli match axel berit cecilia david --count 200 \
    --no-llm --out /tmp/meier_eval.jsonl
```

David has the lowest `statistics_trust` (0.20) and the highest
`opponent_profiling` (0.80), so since the 2026-11-26 flip the opponent picture
weighs most in his belief: 0.80 of it against 0.50 for Cecilia and Elsa.
Standings from before that flip are not comparable with later ones. Measure the standing with the command above instead
of quoting a table here: the numbers go stale as soon as a tactic or a rule
changes.

## Två analysflikar: Matchanalys och Simuleringsanalys (2026-11-26)

Den gamla Analys-fliken heter nu Matchanalys, och bredvid den ligger
Simuleringsanalys. Båda frågar en LLM på samma sätt – modellen föreslår frågor,
frågorna körs mot tabellerna, modellen skriver svaret – men mot olika material:
matchprotokollen i `matchserier/` respektive simuleringsraderna i
`simuleringar/`. Kärnan ligger i `analysis.ask_tables`; `analysis.ask` är bara
en tunn wrapper för matchtabellerna, och `simanalys.ask` skickar in egna
tabeller, egen överblick och egna promptar. `query.run` tar emot sitt schema,
så frågespråket behövde ingen kopia.

Två saker att komma ihåg när fliken ändras:

- Simuleringens filnamn bär tidsstämpeln efter prefixet
  (`simuleringar-2026-12-11-095713.jsonl`), inte först som serierna. Listan
  klipper därför bort `simulering.FILPREFIX` innan den tolkar tiden.
- `sim_player.won_most` är sant för alla som delade högsta antalet vinster, och
  falskt för alla när ingen vann någon match. Det är avsiktligt: noll vinster
  säger inget om spelaren.

## Statistiktilltro och motståndarprofilering (2026-11-26)

Två av parametrarna bytte namn, hela vägen: svenska, engelska nycklar, tabell-
kolumner, frågespråk, webbapp och loggar. `statistics` heter nu
`statistics_trust` och `reading` heter nu `opponent_profiling`; de svenska
namnen är **statistiktilltro** och **motståndarprofilering**. Förut hette de
*statistik* och *bedömningsförmåga*.

Skälet: alla fyra parametrarna svarar på "hur mycket får den här aspekten
styra", inte "hur bra är spelaren". *Bedömningsförmåga* lovade en färdighet som
koden inte har – `opponent_profiling` räknar inte fram bilden av motståndaren,
den väger den. En spelare med 1,0 bedömer alltså inte bättre än en med 0,5,
bara tyngre. *Statistik* var samma sak i mildare form: det lät som en egenskap
hos spelaren i stället för en vikt på sannolikhetstabellen. *Profilering* togs
först, men krockade med fliken Profilen och med `OpponentProfile`; därför
*motståndarprofilering*.

Det finns ingen bakåtkompatibilitet: de gamla nycklarna läses ingenstans.

`PROFIL_NYCKLAR` i `meier/taktik.py`, `profiler/*.yaml`, tabellschemana i
`meier/tables.py` och `meier/simanalys.py`, `AgentParams` i `meier/policy.py`
och texterna använder de nya namnen. Loggar skrivna före bytet har kvar
`statistics`/`reading` i `params` och får migreras om de ska analyseras.
`source = "statistik"` i motståndarbilden är något annat – det är *metoden*
(aritmetik i stället för LLM), inte parametern, och den är orörd.

## Bedömningen görs åt alla, vikten avgör om den syns (2026-11-27)

Spåraren och bedömaren sätts på varje spelare, och `assess_opponents` hoppar inte
över vikten 0. Bilden byggs alltså åt Axel och Berit också, men
`opponent_profile` lämnar den aldrig till dem, så deras drag är oförändrade och
Berits prompt får ingen motståndarrad. Skälet är mätning: analysen får en
bedömare per spelare, inte bara de med en vikt, och `reads` bär alla.

David väger bilden tyngst (0,8 mot 0,5 hos Cecilia och Elsa: statistiktilltro 0,2
mot 0,5). Profileringen biter bara genom statistiktilltron, så det är hos honom
vikten syns i dragen.

Grinden satt på fyra ställen, inte ett: `make_players`, `match._attach_tracker`,
ompåläggningen i serieloopen och den cachade vägen i `web/app.py`. Alla fyra är
borttagna. De tre sista glöms lätt bort – där blev bilden byggd i en spårare som
kastades, så underlaget i protokollet blev tomt i stället för fel.

Klartexten för vikten 0 säger "bedömer men använder det inte"
(`describe_params`, `profiler/axel.yaml`, noten i `Session._assessment`).
`test_docs` jämför README mot `describe_params`, så ändras orden måste README
följa med.

## Bedömaren följer vikten, i alla vägar (2026-11-27)

Regeln bor i `agents.reader.make_reader`: vikten 0 ger en **räknande** bedömare,
annars en modell. Både `StrategicAgent.__init__` och `make_players` går genom
den. Förut låg regeln bara i `make_players`, så appens cachade väg gav Berit en
modell som bedömare medan den ombyggda vägen gav Axel en. Samma kryss gav alltså
olika metod i `reads` beroende på om en slumpspelare råkade sitta vid bordet, och
protokollet skriver inte upp vilken metod som användes.
`tests/test_reader.py::test_bara_den_som_anvander_bilden_far_en_modell_som_bedomer`
låser båda vägarna. Kostnaden är att Berits bild räknas i stället för att
modelleras — den kostade fyra anrop per match och användes aldrig.

## Filip och taktiken beräknande (2026-11-27)

Filip är den sjätte fasta spelaren: försiktighet 0,502, statistiktilltro 0,479,
oförutsägbarhet 0,318, motståndarprofilering 0,42, och speltaktiken
`beräknande`. Enligt användaren (2026-11-27) är han framsimulerad som den bästa
profil och speltaktik vi hittat hittills, alltså ett resultat och inte en
kontrollerad variant. Dokumenten ska därför inte förklara honom som ett
undantag; han står med som alla andra.

Taktiken är tålmodigs tålamod (synchans 0,05/0,30, avstå titt 0,25, bluff vid
öppning 0,02, Meier-regeln) med kallhamrads låga svaj (0,055) och en
livsvikt mellan föräldrarnas (0,40). Talen sattes genom mätning, och det var fel
enligt regeln högst upp i den här filen. De står kvar som de är tills användaren
säger annat, och de ska inte försvaras med siffror.

Två riktningar som är lätta att ta fel på:

- **`synförsprång` är ett försprång, inte en tröskel.** Det läggs till synens
  värde (`BasePolicy.inertia`), så högre värde ger fler synar. Försiktigheten
  skalar det: `synförsprång * (1 - försiktighet)`, alltså hela talet vid 0 och
  inget vid 1. Talet hette `synmarginal` till 2026-11-27. Namnet antydde en
  tröskel, alltså motsatsen till vad koden gör, och döptes om efter användarens
  fråga. Det gamla ordet står i `docs/begrepp.md`.
- **`annans_liv_vikt` är hur mycket en syn kan vinna, inte hur rädd spelaren är.**
  Låg vikt ger få synar. Kallhamrad har 1,00 och synar därför beredvilligt, inte
  försiktigt.

Riktlinjen för texterna: dokumentationen följer koden. Det är användarens beslut
2026-11-27. Ser en text ut att beskriva motsatsen till vad koden gör, är det
texten som ska ändras.

## Görel och delad speltaktik (2026-11-27)

Görel är den sjunde fasta spelaren: försiktighet 0,4964, statistiktilltro
0,4842, oförutsägbarhet 0,3942, motståndarprofilering 0,4028, och
`speltaktik: beräknande` — samma fil som Filip. Talen kom från användaren och
skrevs av rakt in; ingen serie kördes för att ta fram eller kontrollera dem.

Att två spelare pekar på samma taktik är nytt och tillåtet. Provet
`test_axel_behaller_bastaktiken_och_de_andra_har_egna` krävde förut att varje
fast spelare hade sin egen; nu kräver det att bara Filip och Görel delar en.
Delar fler, eller får någon annan `default`, faller provet.

Görel står i standardbordet som appen startar med, alltså sju spelare i stället
för sex. Det går att klicka ur henne i fliken Spelarna.

## Urvalet i simuleringsanalysen sparas (2026-11-26)

Materialet ligger i processminnet, så en omstart tömde det medan kryssen i
webbläsaren såg satta ut – och då svarade `/api/simanalysis/ask` "Inget
material inläst" utan förklaring. Nu sparas namnen i
`last-simanalys.json` i `MEIER_LOCAL_LOG_DIR` när valet ändras, och
`_sim_store_restore()` läser in dem en gång per process, i alla fyra
simanalysvägarna. En fil som hunnit försvinna hoppas över och städas bort ur
filen. `_sim_restored` nollställs i testernas `_client()`, annars blir
testordningen avgörande. Frontend hämtar om källistan när en fråga fallerar,
så kryssen visar serverns läge i stället för det gamla.

## Loggkatalogen heter matchserier (2026-11-26)

Katalogen i loggrepet hette `matchserie/` men heter nu `matchserier/`, i
plural, eftersom den rymmer många serier. Ändringen gjordes med `git mv` i
loggrepet, så historiken hänger med, och `logrepo.MAPPA` pekar på det nya
namnet. Serier som checkats in före bytet ligger i `matchserier/` utan undantag
– det finns ingen gammal katalog kvar att falla tillbaka på. Ser fliken
Matchanalys tom ut efter ett byte, är det klonen som inte hunnit hämta:
`git -C /workspace/meier-logs pull --rebase`.

## Gissningarna som talkolumner (2026-11-26)

`guessed` var en textkolumn med en dict i, och analysen kunde inte korrelera
den mot `true_caution`: frågespråkets `correlate` läser två talkolumner, fick
noll talpar och svarade tomt. Nu ligger gissningarna som
`guessed_caution`/`guessed_statistics_trust`/`guessed_unpredictability`/
`guessed_opponent_profiling`, med `caution_error` och de andra felen mot
`true_*` bredvid, precis som `predictability_error`. Textkolumnen är borta;
råloggen har kvar dict:en i `reads`.

Två saker att veta när analysen svarar "inga värden":

* Gamla serier har inga gissningar alls — de spelades innan fältet fanns, och
  då blir kolumnerna tomma. Facit (`true_*`) finns däremot på varje rad, för
  det kommer ur spelarnas riktiga parametrar.
* `correlate` ger `None` också när underlaget är för litet (färre än tre par)
  eller när ena ledet inte varierar. Det betyder "går inte att räkna", inte
  "kolumnen saknas".

## Fyra egenskaper gissas, en i taget (2026-11-26)

Bedömningen var en tabell över vad motståndaren gjort, inte ett omdöme om
henne. Nu bär `OpponentProfile.guessed` spelarens **tro** om hennes fyra
egenskaper — samma fyra hon själv har (`TRAITS`: `caution`,
`statistics_trust`, `unpredictability`, `opponent_profiling`) — och varje
egenskap gissas för sig ur det som hör till just den:

* `caution_guess`: `1/(1+hennes synfrekvens/bordets)`. Som bordet → 0,5.
* `statistics_trust_guess`: hur nära tärningarnas egen synfrekvens hon ligger
  på de **starka** påståendena (`dice_call_rate(STRONG_BANDS)` ≈ 0,82). Följer
  hon tärningarna blir det 1, lägger hon sig för dem blir det 0. Riktningen
  vändes med `statistics_trust` 2026-11-26: 1 betyder nu att spelaren litar på
  tärningarna. Försiktigheten drar gissningen nedåt, eftersom en försiktig
  spelare synar mindre överallt.
* `unpredictability_guess`: `decision_variety`, alltså hur mycket hon varierar.
* `opponent_profiling_guess`: spridningen i synfrekvens mellan de motståndare
  hon mött minst `GUESS_MIN_MEETINGS` gånger. Behandlar hon alla lika blir den 0.

För det krävdes att spåraren ser **vad** och **vem** ett svar gällde:
`observe_decision(player, action, claim=..., holder=...)`, som `session.py`
matar med `pending_claim` och `self.holder`. Räkningen hamnar i
`decisions_by_band`/`calls_by_band` och `decisions_by_holder`/`calls_by_holder`
och följer med i `evidence()`.

Regler: en egenskap i taget (ingen gissning lånar underlag från en annan), och
en egenskap som underlaget inte räcker för **utelämnas** — aldrig 0,5, som
skulle läsas som "medel". `guess_all` samlar de som går; `describe_traits()`
gör dem till en mening ("Hon väger risk mot vinst, räknar hårt på
tärningarna …") som går till agenten via `describe_opponent(traits=...)`
och till loggen som `guessed`.

Med LLM svarar modellen på fyra frågor, en per egenskap
(`estimated_caution` …), och får underlaget för varje: `_faced` (svar per band)
och `_against` (synar per motståndare). Utan LLM räknar `statistical_profile`
samma fyra ur samma siffror.

Gissningarna styr inga trösklar. Dragets sannolikheter räknas fortfarande ur de
uppmätta frekvenserna; omdömet når agenten som text och loggen som data.

## Bedömningen räknas per fält och per band (2026-11-26)

Två fel i bedömningen, båda i `meier/opponents.py`:

* **Konfidensen räknades på bordet, inte på spelaren.** `confidence` sattes till
  `evidence_strength()`, alltså bordets alla synar. En spelare med två facit fick
  samma konfidens som en med sextio, och eftersom `bluff_factor` dämpade med
  konfidensen fick den tunna bilden lika stort genomslag. Nu finns
  `call_confidence` och `bluff_confidence`, båda räknade ur spelarens egna
  iakttagelser med vikten `n / (n + 6)`.
* **Ett tal för alla nivåer.** Nivåtabellen räknades men användes inte; beslutet
  tog en kvot över alla nivåer, vilket förutsätter att avvikelsen är lika stor på
  alla påståenden. Nu delas nivåerna i fyra band efter rang, och
  `player_bluff_rate` poolar spelarens bandtal mot bordets. `bluff_factor` läser
  bandet påståendet ligger i.

Följder för schemat: `read` har `bluff_by_band`, `call_confidence` och
`bluff_confidence` i stället för `confidence`. Ingen bakåtkompatibilitet — gamla
loggar får tomma kolumner.

Gissningarna ligger som fyra **talkolumner** (`guessed_caution`,
`guessed_statistics_trust`, `guessed_unpredictability`,
`guessed_opponent_profiling`) plus `*_error` mot `true_*`. Först låg de i en
textkolumn (`guessed` med en dict), och då kunde analysen inte korrelera dem:
`correlate` kräver två talkolumner och fick noll talpar. Samma information, men
i den form frågespråket räknar på.

## Intervall som gruppering i frågespråket (2026-11-28)

Frågespråket kunde bara gruppera på råa kolumnvärden. Frågan "dela in
försiktigheten i tiondelar och räkna hur många profiler som hamnar i varje" gick
därför inte att ställa: modellen svarade att binning inte stöds, trots att
planprompten föreslog "ett intervall av en parameter".

En gruppering är nu antingen ett kolumnnamn eller ett objekt:
`{"col": "caution", "bin": 0.1}`. Den ger en kolumn som heter `caution_bin` med
etiketter som `0.3–0.4`, och raderna sorteras på intervallets undre kant även om
frågan inte säger `order`. Etiketten skrivs med det antal decimaler som
intervallbredden kräver, så `0.05` ger `0.05–0.10`.

Tre saker att komma ihåg om `_bin_index` i `meier/query.py`:

- `0.3/0.1` blir `2.9999…` i flyttal. Ett epsilon på `1e-9` lägger värdet på
  rätt kant; utan det hamnar 0,3 i 0.2–0.3.
- Det översta intervallet sluter vid kolumnens största värde. Simuleringsloggen
  rundar de dragna talen till två decimaler, så ungefär 0,5 % av värdena skrivs
  som exakt `1.0`. Utan regeln öppnade de ett eget `1.0–1.1` med ett tiotal
  rader, och modellen lyfte fram det som en avvikelse i stället för att svara
  med de tio spannen.
- Rader utan värde hamnar i `saknas` i stället för att tystas bort, så att
  summan av intervallen alltid är hela urvalet.

Promptarna i `meier/analysis.py` och `meier/simanalys.py` och texten från
`tables.render_schema` beskriver intervallet, annars planerar modellen inga
sådana frågor.

## Frågeverktyget i analysflikarna (2026-11-28)

Analysflikarna hade en enda väg in i materialet: skriv en fråga i fritext och
låt modellen översätta den. Varje undersökning blev ett modellanrop, och en
fråga som modellen inte kunde planera gick inte att ställa alls.

Nu finns **Frågeverktyg** som ett eget kort i båda flikarna. Det kör samma
frågespråk som modellen (`meier/query.py`) direkt: användaren skriver JSON,
trycker Kör frågan och får tabellen. Inga tokens, ingen väntetid.

- `POST /api/analysis/query` och `POST /api/simanalysis/query` tar
  `{"query": {...}}` och svarar med tabellen plus `text`, samma textvy som
  modellen får. Båda går genom `_run_query` i `meier/web/app.py`, som gör
  `QueryError` till 400 med frågespråkets eget meddelande – det räknar upp
  kolumnerna som finns, så en felstavad kolumn går att rätta på plats.
- Diagrammet ritas i webbläsaren ur resultatet (`queryToolChart` i `app.js`):
  gruppkolumnerna blir etiketter och en vald talkolumn blir värden. Servern
  ritar inget och modellen är inte inblandad.
- Sparade frågor ligger i `localStorage` under `meier.queries.<flik>`, alltså i
  webbläsaren och inte i repot. De överlever en omstart av appen men inte en
  annan webbläsare.
- En fråga som modellen körde i ett svar har knappen Öppna i frågeverktyget, så
  svaret går att gräva vidare i utan att skriva om frågan för hand.

## Helge: profilen som kom ur en mätning (2026-11-26)

Helge (`profiler/helge.yaml`, nyckel `helge`) är den enda profilen vars tal inte
kommer ur en idé om spelet utan ur användarens simuleringsstudie: försiktighet
0,35, statistiktilltro 0,40, oförutsägbarhet 0,10, motståndarprofilering 0,05,
och Filips och Görels speltaktik `beräknande`. Talen är användarens; agenten
har inte mätt fram eller justerat något.

Tre saker hänger på honom:

- Han står i `_ORDNING` i `meier/agents/roster.py` efter Görel, och i
  `STANDARD_SPELARE` i `meier/web/app.py`. Det gör standardbordet **åtta**
  spelare i stället för sju, alltså fler LLM-anrop per match. Vill man ha honom
  bara när han klickas i, ta bort raden ur `STANDARD_SPELARE`; registret och
  README påverkas inte.
- `bordet()` i `meier/simulering.py` är oförändrat: simuleringar spelar Axel mot
  slumpspelarna. Helge är alltså inte med i simuleringsmaterialet, och de gamla
  simuleringsfilerna är fortfarande jämförbara.
- `tests/test_taktiker.py` krävde tidigare att bara Filip och Görel delade en
  taktik. Nu delar tre spelare `beräknande`, och testet säger det: `delare ==
  ["filip", "görel", "helge"]`. Ändrar du taktiken för någon av dem ska testet
  ändras medvetet, inte tyst.

## Loggens storlek: en incheckning, och en gräns vid 90 MB (2026-12-14)

Loggrepet blev 7,8 GB. Orsaken var inte mängden matcher utan att seriekörningen
checkade in hela loggfilen efter varje match: en serie på 333 matcher gav 333
commits med nästan samma 115 MB-fil i varje. Två saker är ändrade:

- `_finish_check_in` är nu enda incheckningen. `_check_in` (commit per match)
  och `PUSH_EVERY` är borta. Filen skrivs fortfarande radvis under serien, så
  en avbruten körning behåller det som skrivits.
- `logrepo.commit_and_push` vägrar checka in en fil över `MAX_COMMIT_BYTES`
  (90 MB). Gränsen ligger under `MAX_PUSH_BYTES` (95 MB) med flit: det som
  hamnar i historiken ska gå att pusha. Statusraden säger till redan medan
  serien spelas (`_MatchJob._note_size`), inte först när den är klar.

`_oversized`/`_push_with_retry` finns kvar som skyddsnät för filer som redan
ligger i historiken sedan tidigare. Den gränsen fångar bara pushen; en sådan
fil blockerar varje senare push tills historiken skrivs om.

En 333-matchersserie blir omkring 115 MB, alltså över båda gränserna. Ska långa
serier in i loggrepet krävs att filen delas upp eller att loggen slutar skrivas
in — det är inte gjort, och det ska beslutas av användaren.

## Statistiktilltron vänd, Davids tal rättat och synchansen döpt om (2026-11-26)

`statistics_trust` betyder nu 1 = bara tärningarna, 0 = bara bordets bild, både i
`BasePolicy.belief` och i `statistics_trust_guess`. Profilvärdena är orörda utom
Davids: 0,8 → 0,2, så att hans profilering 0,8 faktiskt väger. Bilden väger 0,8
hos honom mot 0,5 hos Cecilia och Elsa, och Johan följer Davids tal. Serier före
och efter går inte att jämföra.

Orden följer axeln: `_statistics_trust_words` och prompten i `profile_text` säger
"litar på bordet" i den låga ändan och "räknar hårt på tärningarna" i den höga,
inte känsla mot förnuft. Avsnitt 6.04 i `agent-model.md` rättades samtidigt: det
påstod att gissningen mätte `1 − synfrekvens/tärningarnas`.

`synchans_lägst`/`synchans_högst` heter `synrisk_lägst`/`synrisk_högst`: talet är
risken att bli synad, inte en chans spelaren får. Värdena och formeln är
desamma, och en fil som skriver in de gamla namnen avvisas. Etiketten i
taktikfliken säger "Synrisk, lägst".

## Miljön: containern startar om ibland

`/tmp` töms, pip-paketen försvinner och webappen stannar. Repot och
`/workspace/meier-secrets/` överlever. Tecknen är `No module named 'httpx'`,
`No module named 'pytest'` och `could not read Password` (försvunnen
`/tmp/askpush.sh`). Återställ med `pip install -q -r requirements.txt pytest`,
återskapa askpass-hjälparen och kör `./run.sh --background`.

Askpass-hjälparen läser token från `/workspace/meier-secrets/github.token`
(meier-simulator) eller `logs.token` (meier-logs). `GITHUB_TOKEN` är tom i
skalet, så `git push` frågar efter lösenord utan hjälparen:

```
printf '%s\n' '#!/bin/sh' 'case "$1" in' '  Username*) echo "x-access-token" ;;' \
  '  *) cat /workspace/meier-secrets/github.token ;;' 'esac' > /tmp/askpush.sh
chmod +x /tmp/askpush.sh
GIT_ASKPASS=/tmp/askpush.sh git push origin main
```
