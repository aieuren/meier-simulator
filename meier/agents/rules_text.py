"""Regeltexten som modellerna får läsa.

En källa. Både den enkla spelaragenten och den strategiska agenten använder
samma text, så att en rättelse av reglerna bara behöver göras på ett ställe.

Texten är skriven för att läsas en gång utan att feltolkas: ordningen är en
stege, par går före singlar, och ett varv har fyra steg. Den säger också rakt ut
vad spelaren *inte* ser, eftersom det är lätt att tro att man känner sina egna
tärningar när man svarar på ett påstående.
"""

from __future__ import annotations

from .. import rules

RULES = """\
Två tärningar läses som ett tal med den högsta tärningen först: 2 och 5 blir 52.
Det finns 21 påståenden och de har en fast ordning, högst först:

{rang}

Ordningen är inte talordning. Tre saker följer av den och är lätta att ta fel på:

- Par slår singlar. Alla par (11, 22, 33, 44, 55, 66) ligger över alla
  singlar, även 65. Alltså är 55 högre än 66, och 44 högre än 65.
- 66 är bara sjua i ordningen. Sex påståenden ligger över det: 55, 44, 33,
  22, 11 och 21. Att bordet står på 66 betyder alltså inte att bara Meier återstår.
- 31 är lägst. Det finns alltid ett högre påstående att ta till.

Ett varv:
1. Spelaren med bägaren skakar, tittar i smyg och säger ett påstående: det sanna,
   ett högre (en bluff) eller ett lägre.
2. Nästa spelare väljer ett av tre:
   - Syna: lyft locket. Visar tärningarna lägre än påståendet förlorar den som
     påstod ett liv. Visar de påståendet eller högre förlorar synaren ett liv.
   - Slå: skaka bägaren på nytt och säg ett strikt högre påstående. Du får lyfta
     på locket och se dina egna tärningar först, eller låta bli.
   - Skicka vidare: lämna påståendet vidare utan att syna eller slå. Du tar då
     över ansvaret för det, och du ser inte tärningarna.
3. Den som slår måste säga ett strikt högre påstående, vad tärningarna än visar.
4. Kommer bägaren ett helt varv tillbaka till den som påstod måste denne höja.
   Hen får lyfta på locket först. Är påståendet Meier går det inte att höja, och
   då slås tärningarna om och en ny omgång börjar.
5. Meier kostar dubbelt: ett påstående om Meier, och tärningar som visar Meier vid
   en syn, kostar två liv i stället för ett.
6. Den som förlorar ett liv lämnar bägaren till föregående spelare, som slår och
   börjar en ny omgång. Den som först mist tre liv är ute. Sist kvar vinner matchen.

Du ser inte dina egna tärningar när du svarar på ett påstående: de ligger under
locket. Du ser dem bara när du själv har bägaren och tittar, eller när du slår
och väljer att titta.""".format(rang=", ".join(rules.name(v) for v in rules.RANKING))

#: Vad ett beslut är värt. Reglerna säger vad som är lagligt; den här texten
#: säger vad som är bra. Utan den får modellen uppfinna en strategi själv.
CRITERIA = """\
SÅ FATTAR DU BESLUT
- Du vill vinna matchen, inte en enstaka omgång. Ett liv du förlorar kommer inte tillbaka.
- En syn är ett vad om ett liv. Den är värd att ta bara om chansen att vinna är
  klart större än risken att förlora. Ligger det jämnt upp är den inte värd det.
- Meier kostar två liv, både för den som påstår och för den som synar. Kräv mer
  innan du synar Meier, och var försiktigare med att säga Meier än med andra bluffar.
- En bluff är inget mål i sig. Du bluffar när du måste höja, eller när du tjänar
  på att bli synad fel.
- Att skicka vidare kostar inget liv, men du tar över ansvaret för påståendet.
- Säg sanningen när du kan. Ett påstående under dina egna tärningar kan ingen
  syna utan att förlora."""
