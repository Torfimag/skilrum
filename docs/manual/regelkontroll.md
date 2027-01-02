# Regelkontrollen

*Gäller koden i `tools/rights.py`, `running.py`, `recorded.py`, `planted.py`, `hid.py` och `manual.py`. Ändras koden ändras sidan i samma pull request.*

## Vad det gör

Jämför rättighetskartan med hur systemet verkligen är kopplat, och blir röd om något är **mer eller mindre** än kartan säger (R1). Det är inte ett program i systemet, utan en del av testerna på utvecklarens dator och på GitHub.

Kartan är facit, och allt som jämförs står i dess tabeller. Kontrollen säger aldrig om en rättighet är klok, bara om den står där. Kartan i sin tur hålls mot reglerna i `regler.md` av egna test i `./test 1`: bara broker når mappen (R2, R6), den går bara att läsa (R6), visaren får inga tangenter (R19) och ingen får nätverk, skärmbild eller urklipp (R3).

## Tre kontroller

| Kontroll | Jämför | Körs i |
|---|---|---|
| **Konfigurationen** | Kartan med texten som båda `init` får, innan något startar. Det är den text som ligger i startavbilden | `./test 2` |
| **Under drift** | Kartan med det som båda `init` och kärnan rapporterar medan visaren och förmedlaren arbetar. Inget av det kommer från programmen själva | `./test 2` |
| **Manualen** | Varje eget program med sin sida: avsnitt, loggrader och inställningar (BR156) | `./test 1` |

De två första behövs båda. Konfigurationen visar även rättigheter som ingen använder. Rapporten visar vad Genode faktiskt gör av konfigurationen.

## Vad som jämförs

| Punkt | I konfigurationen | Under drift |
|---|---|---|
| Tjänster, för varje program | Exakt kartans, med namn. `any-service`, `any-child` och kopplingar utan namn blir röda | Det som begärts, vem som svarat och vilket namn den fått höra |
| Mappen | Bara broker har en koppling. Filservern och disken får bara läsa | En session, och den är bara för läsning |
| Andra vägar till filerna | Inget annat program har `documents`, `disk` eller avbilden | Samma sak |
| Klockan | Bara programmets egen, med dess eget namn | Samma sak |
| Programfiler, och vem som får fråga broker | Exakt kartans | Samma sak. En fil som aldrig hämtas blir också röd |
| Antal sessioner | *Går inte att ställa in i Genode* | Aldrig fler än kartans *Antal*, och exakt så många i den sista rapporten |
| Programmens egna inställningar | Exakt kartans tabell *Inställningar*. Ett ord som inte står där är rött | *Syns inte i rapporten* |
| Minne och kapabiliteter | Exakt kartans | Det som Genode har delat ut |
| Övervakning | Antalet svar som får utebli, och hur ofta `inner` frågar | *Syns inte i rapporten* |
| Visarens processor (BR203) | Sista platsen i en karta med två rader, i ord som den här versionen av Genode känner till | Var kärnan har lagt varje tråd, även hjälpprogrammets |
| Processortid | Visaren och dess typsnittsserver har lägst ordning | Kärnans egen siffra för varje tråd |
| Typsnittsservern | Bara `.ttf`-filer, en klient, ingen skrivning | Bara visaren har en session |
| Tangentbordet (R19) | `focus: none` för visaren | Eget test, se `viewer.md` |
| Programmen | Inga fler och inga färre än i kartan | Samma sak. Varje levande tråd måste höra till ett program i kartan, eller till det som finns runt systemet i provet |
| Det som programmen ber om | *Syns inte i konfigurationen* | Att få skriva, och vilken turordning. Ord som ingen har läst vad de betyder är röda |

**Det som inte går att tolka är rött.** Genode hoppar över ord som är felstavade eller okända, utan att säga till. Kontrollen gör det aldrig, varken i konfigurationen eller i rapporten.

**Det här måste finnas och se rätt ut, men värdet jämförs inte,** eftersom det inte ger någon något: filserverns eget minne (`ram` vid `rump`), diskens `block_size`, storlek, minne och vilket av de två typsnitten (`size_px`, `cache`, `path`) och skärmens bakgrundsfärg (`color`). Programmet `desk` finns bara i testerna. Dess minne och steg jämförs inte alls, men kopplingarna gör det. I rapporten jämförs inte hur mycket minne som är använt eller som en session betalats med, var trådarna i ett program som får ligga var som helst finns, eller vad ett program kallar sin egen klocka och sitt eget fönster.

**Det som programmen ber om är inte det som de får.** Servern avgör vem som får skriva, och `init` avgör turordningen och tar bort det som konfigurationen inte tillåter *(läst)*. Ett nytt ord i en begäran är ändå rött, eftersom det betyder att ett program gör något som ingen har tittat på. Orden som är lästa står i `ALSO` i `tools/running.py`.

**Runt systemet i provet** finns bara kärnan, den yttersta `init`, dess klocka och `recorder`. De står i `AROUND_IT` i `tools/running.py`, och ingen annan får köra där.

**Ett riktigt system** får inte ha `desk`. Kontrollen har ett läge för det (`real`), där `desk`, `Capture` och `Event` blir röda. Det används bara i ett prov än, eftersom vi inte har någon konfiguration för ett riktigt system. Drivrutinerna ska ha de två tjänsterna där, och de ska först in i kartan.

**Programfilerna** får ett program hämta så ofta det vill. De räknas därför inte i *Antal*.

**Ord för plats:** Genode byter `xpos` och `width` mot `x` och `w` i nästa version. Kontrollen läser båda, och hämtar ur Genodes egen kod vilka som gäller. Ett ord som Genode inte känner till blir rött, eftersom låset annars försvinner utan felmeddelande.

## Flöde

1. `./test 2` bygger startavbilden med den riktiga visaren, den riktiga förmedlaren, mappen och skärmservern.
2. Konfigurationen jämförs med kartan. Det kontrolleras också att den texten verkligen ligger i avbilden.
3. Systemet startar inuti ännu en `init`. Bredvid ligger testprogrammet `recorder`, som skriver ner rapporterna och frågar kärnan var trådarna finns.
4. Varje rapport får högst innehålla det som står i kartan, och varje tråd måste ligga rätt varje gång. Den sista rapporten måste innehålla allt. Startas ett program om mitt i gäller samma krav, utom att det ett ögonblick inte har något minne alls.
5. **Inlagda fel:** alla fel i `tools/planted.py` läggs in, ett i taget, i den riktiga konfigurationen och i den riktiga rapporten. Vart och ett måste bli rött av rätt skäl.
6. **Små ändringar:** varje rad och varje ord i konfigurationen och i Genodes rapport, varje tråd i kärnans lista och varje cell i kartan ändras maskinellt, en i taget. Raden tas bort, står två gånger eller får ett ord till. Ordet stavas fel, försvinner, står två gånger eller får ett annat värde. Allt måste bli rött, utom värdena i listan ovan, och den listan måste stämma exakt. Ingen har valt ut ändringarna, så provet hittar även det som ingen tänkt på.
7. **Återtagandet:** samma system en gång till, där filen tas tillbaka under tiden. Ingen får något nytt i stället.
8. **Tvillingen** startar på riktigt med en visare som har för mycket, och ett program till som läser mappen. Båda kontrollerna måste säga det.

## Inställningar

| Var | Vad |
|---|---|
| `docs/rattighetskarta.md` | Allt som ska gälla. Tabeller som börjar med *Planerat program* räknas inte. **När filväljaren byggs flyttas dess rader upp** |
| `own_config` i `tools/rights.py` | Hur varje programs egen inställningsfil är uppbyggd. Ett nytt program är rött tills det står här |
| `WITHOUT_MEANING`, `COUNTED` och `PAID` i `tools/planted.py` | Värdena som inte jämförs, samma lista som ovan |

## När det blir rött

| Raden innehåller | Betyder |
|---|---|
| `more than the map says` | En rättighet som inte står i kartan. Ta bort den, eller skriv in den i kartan med ett skäl |
| `less than the map says` | Kartan lovar något som inte är kopplat |
| `does not use what the map says` | Kopplat, men aldrig använt. Då ska rättigheten bort |
| `nobody gets`, `other services` | Kartan ger något som den själv säger att ingen får, eller en tjänst som inte finns i dess lista |
| `sessions at once` | Fler, eller till slut färre, än kartans *Antal* |
| `cannot judge`, `cannot read` | Något kontrollen inte förstår. Gör inte kontrollen snällare, utan lär den vad det är |
| `does not know the word` | Genode har bytt namn på ett ord, och låset gäller inte längre |
| `nobody has read what that means` | Ett program ber om något nytt. Läs i Genodes kod vad ordet gör innan det läggs till |
| `a real system may have` | Testprogrammet skulle godkännas i ett riktigt system |
| `not noticed` | Något i konfigurationen, rapporten eller kartan går att ändra utan att kontrollen ser det |
| `the twin failed`, `missed`, `cannot plant` | Kontrollen själv är trasig, eller så har konfigurationen ändrats så att ett inlagt fel inte längre passar |
| `the page …` | Manualsidan stämmer inte med koden |

## Det här ser den inte

- **Om kartan har rätt.** Står en rättighet där är den godkänd, så länge den inte bryter mot reglerna ovan.
- **Hur många sessioner ett övertaget program kan öppna.** *Antal* är vad programmen gör, inte vad de kan. Genode har inget tak för det, utom programmets minne.
- **Vad filerna innehåller.** Kartan har bara deras namn. Att Genodes filer är äkta visar signaturen, som `./test 2` kontrollerar först.
- **Konfigurationen för den yttersta `init` under provet.** Den finns bara för att kunna skriva ner rapporterna och är inte med i det riktiga systemet. Vilka som kör där kontrolleras ändå, se ovan.
- **En kort session mellan två rapporter.** De kommer med en halv sekunds mellanrum. Därför finns även kontrollen av konfigurationen.
- **Om övervakningen verkligen startar om ett program.** Det har egna test, se `broker.md`.
- **En omstart på beställning (R17).** På en långsam dator startar `inner` ibland om ett program under körningen, och då har inget fått mer än kartan säger. Det fasta testet kommer i P3.4.
- **Sculpt.** Där ser konfigurationen annorlunda ut, och Sculpts egen innehåller breda kopplingar. Kontrollen gäller vår egen uppsättning i QEMU.
- **Om en förklaring i manualen är fel.** Bara att något saknas eller är gammalt.
- **Fel i Genode.** Rapporten är Genodes egen beskrivning av vad det gjort.

## Tester

| Test | Visar |
|---|---|
| *rights as the map says, while it runs* | Den riktiga visaren och förmedlaren, mot konfigurationen och mot rapporterna |
| *planted errors* | Ett eller flera inlagda fel för varje punkt ovan. Antalet skrivs ut i körningen |
| *small changes* | Varje ord i konfigurationen och i rapporten, varje tråd och varje cell i kartan. Antalet skrivs ut i körningen |
| *without the test program* | I läget för ett riktigt system är `desk` rött, och utan det är samma konfiguration grön |
| *rights as the map says, when the file is taken back* | Samma jämförelse medan filen tas tillbaka. Genode rapporterar bara när något ändrats, så provet kräver en rapport efter att minnet frigjorts |
| *twin: more rights than the map says* | Genode rapporterar själv det som är fel, utan att texten ändrats |
| *broker and viewer …* och *broker takes the file back …* | Konfigurationen kontrolleras även där. Den enda inställning som ett test får ändra är `take_back_after_ms` |
| `tools/test_rights.py`, `test_recorded.py`, `test_hid.py`, `test_manual.py` | Att kontrollen själv blir röd: trasig karta, karta mot regler, fel plats, okända ord och fel som inte märks |
