# Förmedlaren (`broker`)

*Gäller koden i `components/src/broker` och `logic/src/file.rs`. Ändras koden ändras sidan i samma pull request.*

## Vad det gör

Lånar ut en kopia av en fil till ett program i taget, och tar tillbaka den. **Förmedlaren är betrodd:** den är det enda av våra program som når användarens filer. Därför ska den vara liten och läsas rad för rad.

**I P2.3 finns ingen filväljare än.** Filen heter alltid `document`, och användaren är en klocka: ja direkt, och tillbaka efter en stund. Det byts ut i P3.1.

## Får och får inte

Den fullständiga listan står i `rattighetskarta.md`, och vad visaren och förmedlaren får vänta sig av varandra i `kontrakt.md`. Kortfattat:

| Får | Från | Varför |
|---|---|---|
| Läsa i mappen | Filservern `documents` | Kopiera filen |
| Fråga om tiden | Klockan | Ta tillbaka i tid, och märka om filservern slutat svara |

**Får inte:** ändra något i mappen, nå något annat än mappen, visa något på skärmen eller skicka något ut från datorn.

**Lämnar ut:** en ROM-session per visare, högst fyra. Att öppna den är att be om en fil.

## Så är det byggt

```
visaren ──ROM "file"──> förmedlaren ──File_system, bara läsa──> documents ──Block──> disk ──> avbilden
```

| Del | Språk | Gör |
|---|---|---|
| `logic/src/loan.rs` | Rust | Avgör vem som får filen och när den ska tillbaka |
| `logic/src/file.rs` | Rust | Avgör om en fil får lånas ut: vanlig fil, inte tom, högst 1 MB |
| `components/src/broker/shell.h` | C++ | Gör det logiken säger. Avgör inget själv |
| `components/src/broker/folder.h` | C++ | Läser ur mappen. Det enda stället som gör det |
| `components/src/broker/copy.h` | C++ | Minnet som lånas ut |
| `components/src/broker/main.cc` | C++ | Sessionerna med visarna |
| `documents`, `disk` | Genodes egna | Filservern, och en disk av avbilden. Förmedlaren når aldrig avbilden själv |

## Flöde

1. **En visare öppnar en session.** Den får ett nummer, som den aldrig får veta. Det den skriver i sin begäran läses inte (R4). Är alla fyra platser tagna får den nej.
2. **Logiken avgör** om det är dess tur. Bara en visare i taget får ha en fil, och de andra får nej direkt.
3. **Förmedlaren frågar filservern** vad `document` är och hur stort. En länk, en mapp, en tom fil eller en fil över 1 MB öppnas aldrig (R6).
4. **Den kontrollerar att minnet räcker.** Annars skulle den bli stående och vänta på mer.
5. **Den kopierar filen,** 32 kB i taget, till nytt minne. Först version och längd, sedan filen. Det ska bli exakt så många byte som filservern sagt, varken fler eller färre.
6. **Den släpper minnet och förseglar det.** Efter det kan ingen ändra i kopian, inte ens förmedlaren.
7. **Visaren får kopian.** Allt från 1 till 7 sker medan sessionen öppnas, så svaret finns när visaren frågar.
8. **När filen ska tillbaka** får visaren ett besked och 500 ms på sig. Sedan tar kärnan bort minnet, vad visaren än gör (R10). Försvinner visaren tas filen tillbaka direkt.

En fil på 1 MB tar 20–70 ms att låna ut i QEMU.

## Inställningar

| Namn | Betyder | Standard |
|---|---|---|
| `take_back_after_ms` | När filen tas tillbaka, räknat från att den lånades ut. 0 är aldrig. Finns bara tills filväljaren är byggd | 0 |

Ingen inställning kan ge en rätt. Filens namn står i programmet och inte i konfigurationen (R7).

## Meddelanden och loggrader

Loggen innehåller aldrig filens namn eller innehåll. `N` och `M` är nummer på visaren och på dess begäran.

| I loggen | Betyder |
|---|---|
| `waits for the folder` | Förmedlaren har startat och väntar på filservern |
| `ready` | Mappen går att nå, och visare kan fråga |
| `viewer N, request M: asked` | En visare vill ha en fil |
| `viewer N, request M: lent` | Den har fått en kopia |
| `viewer N, request M: no copy, …` | Ingen kopia blev gjord, och varför: `it is not there`, `not an ordinary file`, `empty`, `too big`, `no room`, `could not be read`. Visaren får inte veta skälet (R5) |
| `viewer N, request M: refused` | Visaren har fått nej. `request 0` betyder att någon annan redan betjänas |
| `viewer N, request M: taken back` | Visaren har fått beskedet, och klockan går |
| `viewer N, request M: freed after T ms` | Minnet är borta, T ms efter beskedet |
| `viewer N, request M: freed` | Minnet är borta, eftersom visaren försvann |
| `a viewer was turned away` | Alla fyra platser är tagna |
| `Error: stopped: …` | Något stämmer inte. Filen är tillbakatagen, och förmedlaren slutar svara så att den startas om |

## När det går fel

| Händelse | Följd |
|---|---|
| Filen saknas, är en länk eller är för stor | Visaren får nej. Nästa kan fråga som vanligt |
| Minnet räcker inte | Samma sak. Kartan ger 3 MB, och 1,9 räcker för en fil på 1 MB |
| Filservern ger för få eller för många byte, eller ett fel | Samma sak. Den halva kopian är borta |
| Filservern slutar svara | Förmedlaren väntar högst en sekund på varje del. Sedan slutar den själv svara, och `inner` startar om den och visaren |
| Filservern är inte igång än | Förmedlaren väntar. Så länge ber den `inner` att inte fråga om den lever, eftersom en omstart inte hjälper |
| Visaren kraschar eller hänger sig | `inner` märker det efter drygt två sekunder. Filen tas tillbaka, och visaren startas om |
| Logiken ger en order som inte kan stämma | Filen tas tillbaka, och förmedlaren slutar svara |

## Tester

| Test | Visar |
|---|---|
| `logic/tests/file.rs` | Vilka filer som får lånas ut, för varje storlek upp till 3 MB |
| *broker lends a file*, *a whole megabyte* | Kopian är exakt filen, med en kontrollsumma, och går att låna igen |
| *broker does not lend …*, sju stycken | För stor, länk, mapp, rör, tom, saknas och för lite minne |
| *file server: …*, åtta stycken | En filserver som ljuger, nekar, tystnar eller är sen att starta. Allt stängs, och nästa visare får filen |
| *viewer tries to reach the other files*, med tvilling | R2: grannfilen, disken och filservern går inte att nå |
| *viewer opens too many sessions* | Den femte får nej, och den som har filen märker inget |
| *viewer tries to change its copy* | Kärnan stoppar den |
| *viewer crashes*, *hangs*, *exits*, med tvilling | Filen kommer tillbaka |
| *viewer with 64 threads* | R10: 502–504 ms, även när visaren tar all processortid den kan |
| *viewer has one processor* och fem till | Låset i BR203, även med två processorer per kärna och för hjälpprogram. Tre av dem är tvillingar |
| *broker tries to change the folder and to get out*, med tvilling | R6: ett program i förmedlarens ställe kan inte skriva, och länkar leder ingenstans |
| *broker and viewer*, *takes the file back* | Den riktiga visaren och den riktiga förmedlaren, där texten läses ur bilden av skärmen |

**Bara provat med testprogrammet `lender`:** att en gammal klocka inte tar nästa fil, att en order som inte stämmer stoppas, och att visarnumren tar slut.

**Inte provat:** riktig dator, en avbild på en riktig disk, Sculpt, och vad som händer om den riktiga förmedlaren kraschar medan filen är utlånad (P3.4).
