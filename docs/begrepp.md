# Begreppslista

Ordlistan finns för oss som bygger och skriver om simulatorn. Den håller reda på
vilka ord vi använder och vilka vi lagt bort. Vad begreppen betyder i sitt
sammanhang står i [om-meier-simulatorn.md](om-meier-simulatorn.md),
[agent-model.md](agent-model.md) och [regler/meier-regler.md](regler/meier-regler.md);
här står bara termen och en rad om vad den är.

## Så underhålls listan

- Två sektioner, och bara två: ord vi använder, och ord vi inte använder.
- En term per rad med en kort mening: vad det är, inte hur det fungerar. Behöver
  läsaren mer är det dokumenten ovan som gäller.
- Kodnamnet står i parentes efter ordet när koden har ett eget namn, i backticks.
  Svenska först; engelska bara som kodnamn.
- Alfabetisk ordning i båda sektionerna, med å, ä och ö sist.
- Ett nytt ord som vi kommer överens om i en tråd ska in här i samma ändring som
  inför det, även när ordet bara byts i en enda fil.
- Byter vi ord flyttas det gamla till "Ord vi inte använder" med ersättningen
  bredvid. Raden stryks inte, för den som minns det gamla ordet ska hitta hit.
- Bara hela begrepp får en rad. Böjningar och stavningsvarianter skrivs inte ut
  som egna rader.

## Ord vi använder

| Term | Vad det är |
|---|---|
| Anrop (`calls`) | Ett svar från LLM:en; räknas per modell och per roll. |
| Antaganden (`antaganden`) | Taktikfilens tal om bordet: hur ofta något händer där. |
| Avbrott (`abort`) | Matchen stängs efter tre Meier-omgångar i rad utan livsförlust; ingen vinner. |
| Bastaktik (`default`) | Den speltaktik som finns först; nya taktiker jämförs mot den. |
| Bedöma | Att av offentligt beteende dra slutsatser om en motståndare. |
| Bedömare (`OpponentReader`) | Den som gör bedömningen: LLM:en när den är på, annars formeln. |
| Bedömning (`assess`) | Bilden av en motståndare; görs om en gång per match. |
| Bedömningsanrop (`reader_calls`) | Den del av anropen som gick till bedömningen i stället för till dragen. |
| Beteende (`beteende`) | Taktikfilens rattar: hur spelaren väger och hur mycket den vinglar. |
| Bild | Det bedömaren kommer fram till om en motståndare. |
| Bluff | Ett påstående som är högre än tärningarna visar. |
| Bordet | Tillståndet som följer med mellan matcherna i en serie. |
| Bortfall (`failures`, `kind`) | En match som inte spelades klart; typen är `llm` eller `oväntat`. |
| Bära påståendet | Att vara den som betalar om påståendet fälls. |
| Försiktighet (`caution`) | Parametern som styr hur gärna spelaren undviker risk. |
| Förutseende (`förutseende`) | Förmågan i profilen som styr hur mycket av platsen som vägs in i passet. |
| Genomskåda | Att kunna förutse en spelares drag ur mönstret. |
| Gissning (`guessed`) | Bedömarens tro om en av motståndarens fyra egenskaper, en i taget. |
| Grundtaktik (`BasePolicy`) | Den fasta räkneregeln som spelar när LLM:en är av. |
| Höja | Att säga ett strikt högre påstående än det som står. |
| Kliv | Höjningens storlek: hur många steg över påståendet. Synligt för alla. |
| Konfiguration | Ett byte av parametrar eller speltaktik för en spelare; sker mellan serier. |
| Kvot (`MEIER_MAX_RPM`) | Taket för hur många anrop per minut som får göras. |
| Liv (`lives`) | Spelets valuta: spelaren har tre, och en fälld syn kostar ett. |
| LLM (`llm`) | Språkmodellen som kan välja drag och göra bedömningar. |
| LLM:en bedömer motståndarna (`read_with_llm`) | Valet att låta LLM:en göra bedömningen. |
| LLM:en väljer dragen (`decide_with_llm`) | Valet att låta LLM:en göra dragen. |
| Loggen (`log`) | Protokollet för en serie, som fil och i loggrepet. |
| Läge (`mode`) | Vem som beslutade i en match: `policy`, `llm` eller `mixed`. |
| Match | Många omgångar i följd, till dess att en spelare står kvar. |
| Meier | Påståendet 21, spelets högsta; kostar två liv. |
| Meier-varv (`lap`) | Meier utan syn ett helt varv; omgången tar slut utan livsförlust. |
| Minne (`minne`) | Förmågan i profilen som styr hur långt bakåt motståndarbilden byggs. |
| Motståndarprofil (`OpponentProfile`) | Bedömarens bild av en motståndare, i tal. |
| Motståndarprofilering (`opponent_profiling`) | Parametern som avgör hur mycket bilden får styra dragen. |
| Oförutsägbarhet (`unpredictability`) | Parametern som styr hur mycket spelaren varierar sig. |
| Omgång (`round`) | Från första påståendet till syn, eller till ett Meier-varv. |
| Partiell pooling (`POOL_STRENGTH`) | Att dra spelarens eget tal mot bordets med en vikt som växer med antalet facit. |
| Plats | Var i varvet spelaren sitter när den svarar på ett påstående. |
| Profil (`profile`) | De sex värdena, utan speltaktik; spelaren pekar på en profil. |
| Protokoll (`protocol`) | Den loggade redogörelsen för en match. |
| Påstående (`claim`) | Det en spelare säger att tärningarna visar. |
| Påståendeband (`LEVEL_BANDS`) | Fyra grupper av påståenden efter rang, som bär var sin bluff-frekvens. |
| Roll (`role`) | En av spelarna, med namn och profil. |
| Sammanställning (`OpponentTracker`) | Sekreterarens räkning av vad som hänt vid bordet, utan tolkning. |
| Sekreteraren | Den aritmetiska bokföringen som ger bedömaren underlag. |
| Serie | Många matcher i följd vid samma bord. |
| Simulering (`simulering`) | En serie matcher med ny dragning av slumpspelarnas profiler. |
| Skicka vidare | Att ta över påståendet utan att höja. |
| Slump (`jitter`) | Oförutsägbarheten som kan flytta en värdering; loggen säger att slumpen avgjorde. |
| Slumpmarginal för spelvärde (`svaj_i_spelvärde`) | Hur mycket slumpen som mest får rubba spelvärdet, mätt i liv. |
| Slå | Att skaka en ny bägare. |
| Spelare (`player`) | Ett namn, en beskrivning och en pekare till en profil och en speltaktik. |
| Spelarnamn (`spelarnamn`) | Spelarens namn i profilfilen. Filnamnet är nyckeln, namnet är det som syns. |
| Speltaktik (`tactic`) | Hur spelaren väljer drag: formeln bor i koden, talen och reglerna i taktikfilen. |
| Spelvärde (`value`) | Storheten: talet spelaren räknar fram per svar, mätt i liv, och väljer det högsta av. |
| Statistiktilltro (`statistics_trust`) | Hur mycket tärningarna väger mot bordets bild: 1 bara tärningarna, 0 bara bilden. |
| Svar (`response`) | Det spelaren svarar på ett påstående med: syna, skicka vidare eller slå. |
| Syna (`decide_call`) | Att ifrågasätta påståendet; den som har fel tappar liv. |
| Synförsprång (`synförsprång`) | Synens största försprång i spelvärde, vid försiktighet 0. Försiktigheten skalar det. |
| Synrisk (`synrisk_lägst`, `synrisk_högst`) | Antagandet om hur ofta en motståndare synar; antalet svarare räknas in. |
| Taktikregel (`taktikregel`) | Regel i taktikfilen som prövas före formeln; första träffen gäller. |
| Titta | Att lyfta på locket och se sina egna tärningar. |
| Tolka | Att LLM:en gör en bild av sammanställningen. |
| Trolig höjning (`bluffkliv`) | En höjning som statistiken säger är trolig, så att klivet inte avslöjar handen. |
| Tärningarna visar (`shown`) | Utfallet spelaren ser när den tittat. |
| Underlag (`UNDERLAG`) | Det en taktikregel får läsa vid ett beslut, utan tärningarna. |
| Underspel | Ett påstående under spelarens egna tärningar: sant, men svagare än handen. |
| Varv | Bägarens väg laget runt med samma påstående. |
| Värdet av annans liv (`annans_liv_vikt`) | Vad en motståndares förlorade liv räknas som i spelvärdet, i andel av ett eget. |
| Öppna omgången | Att säga det första påståendet i en omgång. |

## Ord vi inte använder

| Ord | Använd i stället |
|---|---|
| bedömningsförmåga | motståndarprofilering (`opponent_profiling`) |
| blint, spelar blint | utan bild av motståndarna |
| brus, brusar, brusigt | slumpen, slumpar, osäkert |
| brytare, LLM-brytare | val (LLM eller inte) |
| går att läsa, om ett mönster | går att genomskåda |
| hållare | den som bär påståendet |
| livsvärde | spelvärde |
| livsöverskott | spelvärde |
| läsa, läser, om motståndare | bedöma, bedömer |
| läsanrop | bedömningsanrop |
| läsare | bedömare |
| läsning | bedömning |
| lättläst | lätt att genomskåda |
| modell, om LLM:en | LLM; modell bara om leverantörens modellnamn, och spelmodellen om simulatorns egen modell |
| omfång, omfånget | underlag (`UNDERLAG`) |
| persona | profil (`profile`) |
| personlighet | profil (`profile`) |
| runda | omgång (`round`) |
| språkmodell | LLM |
| statistik | statistiktilltro (`statistics_trust`) |
| synförsprång_per_försiktighet | synförsprång (`synförsprång`), skalat med försiktigheten |
| synmarginal | synförsprång (`synförsprång`) |
| tal (`tal`) | antaganden (`antaganden`) och beteende (`beteende`) |
| titta på motståndarna | bedöma motståndarna; titta gäller bara egna tärningar |
| undantag (`undantag`) | taktikregel (`taktikregel`) |
| utvärderingsläge | utan LLM |
| värde i liv, värt i liv | spelvärde |
