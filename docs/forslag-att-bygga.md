# Förslag att bygga in

En levande lista över saker vi kan bygga in i simulatorn, och idéer som dyker upp
efter hand. **Inget här är beslutat.** Listan finns för att samla, inte för att
lova. När en punkt blir arbete flyttar den till [att-gora.md](att-gora.md) med ett
beslut bakom sig.

Så underhålls listan:

- En punkt per rad, numrerad i den ordning den kom in. Numren flyttas aldrig, för
  då tappar trådarna varandra.
- Varje punkt säger **vad den kräver**, inte bara vad den vill: ett tal, en flagga
  eller en ny mekanik.
- Lägg till när vi kommer på något. Stryk inget; skriv i stället vad som hände.
- Punkter som redan är byggda eller medvetet uppskjutna står kvar med sin status,
  så att de inte föreslås igen.

## Så läses listan

Spelarna har i dag ett rikt språk för vad de **tror** om de andra och ett fattigt
för vad de **gör**. Av taktikfilens tal beskriver de flesta en tro:
`synchans_lägst` och `synchans_högst` (hur ofta jag räknar med att bli synad),
`bluff_oppning` (hur ofta jag tror att en öppning är falsk) och klivtalen (hur
klivet flyttar min bild av påståendet). Bara tre beskriver en handling:
`avstå_titt_andel`, `bluffkliv` och `minne`.

Därför känns många punkter nedan inte som vikter. Det finns tre sorter:

| Sort | Vad det är | Vad det kostar |
|---|---|---|
| **Tal** | En vikt eller tröskel som flyttar spelaren längs en axel den redan har | Litet. En rad i taktikfilen. |
| **Flagga** | Ett val mellan två kända vägar, som `bluffkliv` | Litet. En flagga och en gren i formeln. |
| **Skäl** | Ett drag vars värde ligger i vad det gör med nästa spelare eller med bilden av mig | Stort. Kräver att beslutet ser något utanför spelarens egen position. |

Ett skäl går inte att sätta som ett tal. Talet skulle bara säga *hur mycket* av
ett drag spelaren gör, inte *varför* den gör det. Att höja `oförutsägbarhet` gör
spelaren ojämnare, inte klokare.

## Tio saker en verklig spelare gör som Helge inte gör

Listan kom från en genomgång av vad som skiljer en människa vid bordet från
regelspelaren. Punkt 1–6 går att bygga in och mäta. Punkt 7–10 är svårare, och
punkt 9 kräver en kanal som simulatorn inte har.

| # | Punkten | Kräver | Läge i dag |
|---|---|---|---|
| 1 | **Räknar med sina liv.** Man spelar annorlunda med ett liv kvar än med tre. | Att formeln ser `liv` | Halvt. `liv` finns i omfånget för undantag, men `decide_call` tar emot det och räknar inte med det. En taktik kan redan skriva ett undantag på liv. |
| 2 | **Räknar med antalet spelare.** Två mot varandra är ett annat spel än fem runt bordet. | Bordets storlek i beslutet | Inget. `CALL_ODDS` beror bara på påståendet och `_p_called` är en fast kurva. Antalet syns i loggen men når aldrig formeln. |
| 3 | **Tänker på vem som sitter efter.** Man ger gärna ett svårt påstående till den som leder eller bara har ett liv kvar. | Nästa spelare och dennes liv | Inget, utom vid fullt varv: där skickas nästa spelares namn med till agenten, men formeln läser det inte. |
| 4 | **Bedömer klivet.** Den som måste slå 54 och säger 61 är misstänkt, medan 66 kan vara ärligt. | Tro som flyttas av klivet | Byggt men avstängt. `klivvikt` och de tre klivandelarna står på noll. Notera att det är trosidan, inte görsidan. |
| 5 | **Väljer höjningens storlek med flit.** Man hoppar högt för att pressa, eller lägger sig strax under ett jobbigt tal. | Ett val bland lagliga påståenden, med ett skäl | Inget. `decide_raise` tar minsta lagliga eller drar ur tärningarnas fördelning. |
| 6 | **Bluffar frivilligt, också nedåt.** Man ljuger i öppningen, eller säger mindre än man har för att lägga en fälla. | Att påståendet blir ett val | Omöjligt i dag. `claim = shown` när det är lagligt, så en öppning är alltid sann och ett påstående under tärningarna finns inte. `bluff_oppning` är en tro om andras öppningar, inte ett eget drag. |
| 7 | **Uppdaterar bilden av kompisarna under kvällen.** "Pelle har bluffat två gånger nu." | Fönster över de senaste avslöjandena | Byggt. `minne` i taktikfilen, se `docs/agent-model.md`. |
| 8 | **Bygger ett rykte och använder det.** Man är ärlig länge och bluffar sedan när det verkligen gäller. | En bild av mig i de andras huvuden, och ett val som spenderar den | Inget. Bedömaren tittar bara utåt. |
| 9 | **Uppfattar kroppsspråk och prat.** Tvekan, tonläge, hur länge någon tittar under locket. | En kanal som inte finns | Omöjligt utan en påhittad signal. Simulatorn har ingen kropp. En sådan signal skulle vara en ny mekanik, inte en taktik. |
| 10 | **Har andra mål än att överleva.** Hämnd, att slå ut en viss kompis, eller en vild chans för att det är roligt. | Ett mål som inte är egna liv | Inget. Allt värderas i egna liv, och `annans_liv_vikt` är symmetrisk. Underlaget finns: sammanställningen vet redan vem som synat vem. |

## Fler förslag

| # | Förslaget | Kräver | Läge i dag |
|---|---|---|---|
| 11 | **Den som bär påståendet vet om det är sant när bärningen kommer tillbaka.** Går ett påstående ett helt varv utan syn får den som sa det bärningen tillbaka. Den vet då om påståendet var sant, och det vet ingen annan. | Att kunskapen når beslutet | Inget. `announce_full_lap` ger bara valet att titta eller inte titta; formeln får inte veta om det stående påståendet var sant. Se avsnittet nedan. |
| 12 | **Bordets passivitet lärs inte in.** Att ett påstående gick ett helt varv utan syn är den starkaste signalen om hur passivt bordet är, och den når aldrig `_p_called`, som är en fast kurva. | Att sammanställningen räknar hur ofta bordet avstår | Inget. Hör till sammanställningen, inte till taktiken. |
| 13 | **Underspel.** Ett påstående under spelarens egna tärningar, sant men svagare än handen. | Samma som punkt 6 | Ordet finns i begreppslistan, men ingen taktik kan välja det. |
| 14 | **"Skicka vidare" är en insats, och ringens längd avgör vad den är värd.** Den som skickar vidare tar över ansvaret, och nästa spelare kan syna och få *den* att betala. Ju fler som sitter efter mig, desto större är risken att någon av dem synar. Sitter jag sist före den som satte påståendet är det nästan gratis, för då måste den höja och ta tillbaka ansvaret. | Att formeln vet hur många som sitter efter | Inget. `_hold_value` prisar "skicka vidare" med `_p_called`, som bara beror på påståendet och inte på hur många som kan syna efter mig. |

## Punkt 11, och varför det inte blir en syn

Det ligger nära att tro att den som får bärningen tillbaka ska **syna** ett
påstående den vet är falskt, och mekaniken bjuder in till det. Ansvaret flyttar
nämligen med varje "skicka vidare": `holder` i `meier/session.py` sätts till den
som skickar vidare, och `_resolve_call` låter `holder` betala. Efter ett helt varv
är det alltså **den som skickade vidare sist** som förlorar livet, inte den som
satte påståendet. En syn från den som satte påståendet hade kostat någon annan.

Men reglerna säger att den som får bägaren tillbaka **måste höja**
([meier-regler.md](regler/meier-regler.md), "Helt varv tillbaka"), och det måste
stå så. Fick den som bluffat syna efter ett helt varv skulle bluffen bli gratis:
ljug, låt varvet gå, syna, och ta ett liv av den som skickade vidare sist. Det är
den påtvingade höjningen som gör bluffen farlig.

Det som däremot är sant, och som ingenting i koden gör:

- **Kunskapen används inte alls.** Den som vet att det stående påståendet var
  falskt vet också att varje annan spelare som synar det vinner. Den vet att den
  är avslöjad om någon synar, och den vet att bordet just avstod. Inget av det når
  formeln.
- **Valet som finns är titta eller inte.** `decide_full_lap` väljer bara mellan de
  två. En spelare som vet att påståendet var falskt har skäl att titta, för den
  måste veta vad den kan säga härnäst. En som vet att det var sant har skäl att
  höja utan att titta. Det skälet finns inte i dag.

Vägen dit är densamma som för punkt 3: ge situationen ett namn mer, så att
undantagen kan läsa den, och låt taktiken säga vad som gäller. Formeln ska inte
veta något om bordet som taktiken inte har bett om.

## Redan byggt eller uppskjutet

- Ordningen i historiken, alltså att väga in *ändrat* beteende, står under
  "Inte nu" i [att-gora.md](att-gora.md).
- Två taktiker till (`troskel` och `min_hojning`) är beslutade men inte byggda,
  se samma fil.
