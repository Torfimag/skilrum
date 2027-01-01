# Regelkontrollen

*Gäller koden i `tools/rights.py`, `running.py`, `recorded.py`, `planted.py`, `hid.py` och `manual.py`. Ändras koden ändras sidan i samma pull request.*

## Vad det gör

Jämför rättighetskartan med hur systemet verkligen är kopplat, och blir röd om något är **mer eller mindre** än kartan säger (R1). Det är inte ett program i systemet, utan en del av testerna på utvecklarens dator och på GitHub.

Kartan är facit. Kontrollen säger aldrig om en rättighet är klok, bara om den står där.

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
| Mappen | Bara broker har en koppling. Filservern och disken får bara läsa | Exakt en session, och den är bara för läsning |
| Andra vägar till filerna | Inget annat program har `documents`, `disk` eller avbilden | Samma sak |
| Klockan | Bara programmets egen, med dess eget namn | Samma sak |
| Programfiler, och vem som får fråga broker | Exakt kartans | Samma sak. En fil som aldrig hämtas blir också röd |
| Minne och kapabiliteter | Exakt kartans | Det som Genode har delat ut |
| Övervakning | Antalet svar som får utebli, och hur ofta `inner` frågar | *Syns inte i rapporten* |
| Visarens processor (BR203) | Sista platsen i en karta med två rader, i ord som den här versionen av Genode känner till | Var kärnan har lagt varje tråd, även hjälpprogrammets |
| Processortid | Visaren och dess typsnittsserver har lägst ordning | Kärnans egen siffra för varje tråd |
| Typsnittsservern | Bara `.ttf`-filer, en klient, ingen skrivning | Bara visaren har en session |
| Tangentbordet (R19) | `focus: none` för visaren | Eget test, se `viewer.md` |
| Programmen | Inga fler och inga färre än i kartan | Samma sak |

**Det som inte går att tolka är rött.** Genode hoppar över ord som är felstavade. Kontrollen gör det aldrig.

**Ord för plats:** Genode byter `xpos` och `width` mot `x` och `w` i nästa version. Kontrollen läser båda, och hämtar ur Genodes egen kod vilka som gäller. Ett ord som Genode inte känner till blir rött, eftersom låset annars försvinner utan felmeddelande.

## Flöde

1. `./test 2` bygger startavbilden med den riktiga visaren, den riktiga förmedlaren, mappen och skärmservern.
2. Konfigurationen jämförs med kartan. Det kontrolleras också att den texten verkligen ligger i avbilden.
3. Systemet startar inuti ännu en `init`. Bredvid ligger testprogrammet `recorder`, som skriver ner rapporterna och frågar kärnan var trådarna finns.
4. Varje rapport får högst innehålla det som står i kartan, och varje tråd måste ligga rätt varje gång. Den sista rapporten måste innehålla allt. Startas ett program om mitt i gäller samma krav.
5. **Inlagda fel:** alla fel i `tools/planted.py` läggs in, ett i taget, i den riktiga konfigurationen och i den riktiga rapporten. Vart och ett måste bli rött av rätt skäl.
6. **Tvillingen** startar på riktigt med en visare som har för mycket, och ett program till som läser mappen. Båda kontrollerna måste säga det.

## Inställningar

| Var | Vad |
|---|---|
| `docs/rattighetskarta.md` | Allt som ska gälla. Kolumnen *Steg* avgör vad som räknas |
| `STEPS` i `tools/rights.py` | Vilka steg som är byggda, i dag P2. **Läggs P3 till räknas filväljarens rader med** |
| `DESK` i `tools/rights.py` | Testprogrammet som spelar skärm, mus och tangentbord i stället för drivrutiner |

## När det blir rött

| Raden innehåller | Betyder |
|---|---|
| `more than the map says` | En rättighet som inte står i kartan. Ta bort den, eller skriv in den i kartan med ett skäl |
| `less than the map says` | Kartan lovar något som inte är kopplat |
| `does not use what the map says` | Kopplat, men aldrig använt. Då ska rättigheten bort |
| `cannot judge`, `cannot read` | Något kontrollen inte förstår. Gör inte kontrollen snällare, utan lär den vad det är |
| `does not know the word` | Genode har bytt namn på ett ord, och låset gäller inte längre |
| `the twin failed`, `missed`, `cannot plant` | Kontrollen själv är trasig, eller så har konfigurationen ändrats så att ett inlagt fel inte längre passar |
| `the page …` | Manualsidan stämmer inte med koden |

## Det här ser den inte

- **Om kartan har rätt.** Står en rättighet där är den godkänd.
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
| *twin: more rights than the map says* | Genode rapporterar själv det som är fel, utan att texten ändrats |
| *broker and viewer …*, två stycken | Konfigurationen kontrolleras även där |
| `tools/test_rights.py`, `test_recorded.py`, `test_hid.py`, `test_manual.py` | Att kontrollen själv blir röd: trasig karta, fel plats, okända ord och inlagda fel som inte märks |
