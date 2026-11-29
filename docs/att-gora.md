# Att göra

Beslutade ändringar som inte är gjorda än. Inget i den här filen är infört.

Bakåtkompatibilitet behövs inte. Loggarna kan slängas och matcherna köras om, så
ett ändrat loggformat är fritt fram.

## 1. Alla påståenden ska räknas, med typ

I dag räknas bara påståenden där spelaren tittat på sina tärningar. Två slag
försvinner helt ur motståndarprofilen:

- eget slag, utan att titta, och sedan påstående
- buren vidare utan att titta: spelaren skickar vidare samma påstående

Speltekniskt är de likvärdiga med ett påstående efter titt. Den som skickar
vidare bär till och med risken, för hållaren förlorar livet när ett påstående
fälls av en syn. Ändå lämnar den handlingen inget spår i profilen.

Ändringen: räkna varje påstående, med en typ — efter titt, utan titt, buret
vidare, full runda. Vikten ska inte bakas in i räkningen. Sekreteraren räknar
per typ, läsaren dömer.

## 2. Byt namn på "tvingad höjning"

Sitsen är inte mer tvingande än någon annan höjningssits. Spelaren väljer
fortfarande om hen ska titta och hur högt hen hoppar. Det enda som skiljer är
att skicka vidare inte finns som alternativ.

Namnet bör beskriva situationen i stället för känslan av tvång, till exempel
full runda utan syn. Koden, loggen och dokumentationen använder samma ord.
