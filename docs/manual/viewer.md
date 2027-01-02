# Visaren (`viewer`)

*Första sidan i den tekniska manualen. Gäller koden i `components/src/viewer` och `text/`. Ändras koden ändras sidan i samma pull request.*

![Visarens fönster med en exempelfil](viewer.png)

## Vad det gör

Visar den fil som användaren valt, som ren text i ett eget fönster. **Visaren är inte betrodd:** vi räknar med att den som skrivit filen kan ha tagit över den, och skyddet ligger i det som finns runt omkring.

## Får och får inte

Den fullständiga listan står i `rattighetskarta.md`. Kortfattat:

| Får | Från | Varför |
|---|---|---|
| Läsa den lånade kopian av filen | Förmedlaren | Den ska visas |
| Rita i sitt eget fönster, och se muspekaren när den är över det | Skärmservern | Visa och bläddra |
| Läsa två typsnitt | En egen typsnittsserver | Dialogbiblioteket |
| Fråga om tiden | Klockan | Bläddra i jämn takt |

**Får inte:** säga vilken fil den vill ha, ändra filen, behålla den när den tas tillbaka, få tangenttryckningar, nå andra filer eller skicka något ut från datorn.

**Får inte heller klick eller mushjul.** Genodes skärmserver har en enda inställning för klick, hjul och tangenter. Stängs tangenterna av försvinner de andra också *(provat)*. Därför bläddrar man genom att peka.

## Så är det byggt

| Del | Språk | Gör |
|---|---|---|
| `text/` | Rust | Kontrollerar kopian, delar filen i rader och gör koder av det som inte är text. Vet inget om Genode |
| `boundary/text/` | Rust | Gränsen mellan C++ och Rust, för just visaren. Byggs för sig och hamnar aldrig i de betrodda programmen |
| `components/src/viewer/main.cc` | C++ | Lånar filen, ritar fönstret och bläddrar |
| `components/src/viewer/words.h` | C++ | Alla ord som syns i fönstret, på ett ställe (BR142) |
| `menu_view` | Genodes eget | Ritar. Körs inuti visaren och når inget som visaren inte når |

Filen kopieras aldrig. Visaren läser direkt ur den lånade kopian och minns bara var översta raden börjar. Därför behöver den lika mycket minne för en fil på 1 MB som för en liten.

## Flöde

1. **Visaren ber om en fil** genom att öppna en session hos förmedlaren. Begäran innehåller inget om vilken fil (R4).
2. **Den ber om att få besked** om filen tas tillbaka. Det görs före allt annat, så att inget besked kan missas.
3. **Den hämtar kopian** och kontrollerar i tur och ordning: att det finns en, att minnet inte är större än en fil på 1 MB kräver, att versionen är 1, och att längden ryms i minnet. Först då läses filen.
4. **Den visar 30 rader** med högst 80 tecken. En längre rad fortsätter på nästa.
5. **Pekar användaren på *Point here to go down*** bläddrar den nedåt, och på *Point here to go up* uppåt, först tio rader i sekunden. Takten dubblas varje sekund. Slutet på en vanlig textfil på 1 MB nås på ungefär elva sekunder. Finns inget mer åt det hållet är knappen tom.
6. **När filen tas tillbaka** släpper visaren den direkt och skriver det i fönstret. 500 ms efter beskedet tar kärnan bort minnet, vad visaren än gör (R10).

## Vad som visas som vad

| I filen | I fönstret |
|---|---|
| ASCII, `¡` till `ÿ`, och `– — ‘ ’ “ ” „ • … €` | Som det är |
| Radslut, `LF` eller `CR LF` | Ny rad |
| Tabb | Mellanslag fram till nästa kolumn som är delbar med åtta |
| Hårt mellanslag | Mellanslag |
| Andra tecken, även osynliga och sådana som vänder skrivriktningen | `\u{202E}` |
| Byte som inte är text | `\x{FF}` |

Listan är längre än den för filnamn (R8). Där utesluts tecken som kan förväxlas. Här räcker det att de syns, och `./test 2` kontrollerar att Genodes typsnitt har dem alla.

## Inställningar

Inga. Gränserna för minne och kapabiliteter står i `rattighetskarta.md`, och testerna läser dem därifrån.

## Meddelanden och loggrader

| I loggen | Betyder |
|---|---|
| `shows a file of N bytes` | Kopian är godkänd och visas |
| `has no file to show: No file.` | Förmedlaren sa nej. Visaren får inte veta varför |
| `has no file to show: The file could not be read.` | Kopian följer inte kontraktet: fel version, falsk längd eller för stor |
| `has no file to show: The file is empty.` | Filen har 0 byte. Förmedlaren ska aldrig låna ut en sådan |
| `let go of the file` | Filen togs tillbaka och är släppt |

Rader som kommer från Genodes hjälpprogram, inte från visaren själv:

| I loggen | Betyder |
|---|---|
| `Warning: view: RAM upgrade of Gui failed` | Ofarlig. `menu_view` ber om mer minne vid starten och får det av visaren |
| `child "view" requests resources` | Samma sak |
| `Warning: attempt to handle the same signal context twice (nested)`, från `view` | Kommer från Genodes hjälpprogram vid snabb bläddring. Bilden blev rätt ändå. Orsaken är inte utredd |

**Inget av detta är bevis.** En övertagen visare kan skriva vad som helst i sin egen logg.

I fönstret står samma ord, och `The file has been taken back.` när filen är återtagen. Nederst står vilka byte som visas, till exempel `Bytes 1-967 of 7681`.

## När det går fel

| Händelse | Följd |
|---|---|
| Förmedlaren säger nej, eller har inga lediga platser | Fönstret säger *No file.* Visaren lever vidare |
| Kopian ljuger om sin längd | Inget utanför kopian läses. Fönstret säger att filen inte gick att läsa |
| Visaren släpper inte filen i tid | Kärnan stoppar den |
| Visaren kraschar eller hänger sig | Den startas om efter drygt två sekunder och ber om en ny fil |
| Minnet räcker inte | Inget fönster, och `requests resources` i loggen. Provat: 8 MB räcker nätt och jämnt, 7 MB inte. Kartan ger 12 |
| Filen är 1 MB utan radslut | Bläddring uppåt kostar cirka 40 ms per steg, eftersom raderna räknas från filens början |

## Tester

| Test | Visar |
|---|---|
| `text/tests/text.rs` | Rader, koder, falska längder och bläddring, även i filer på 1 MB |
| `./test deep` | Att små ändringar i koden märks, och att slumpade filer inte ställer till något |
| *viewer shows a file* | En slumpad text går att läsa **i bilden av skärmen**, inte bara i loggen |
| *viewer shows what is not text as codes* | Koderna syns i bilden |
| *viewer goes to the end of a megabyte* | Slutet av en fil på 1 MB, med kartans minnesgräns |
| *file taken back from the viewer* | Texten försvinner ur fönstret, och visaren lever vidare |
| *viewer gets no file*, *no session*, *a copy with a false length* | Alla sätt att få nej |
| *no keys to the viewer*, med tvilling | R19: inga tangenter, även när användaren klickar i fönstret eller håller knappen nere |
| *viewer tries to change the fonts*, med tvilling | Typsnittsservern går inte att ändra |

| *broker and viewer*, *broker takes the file back* | Samma sak med den riktiga förmedlaren, se `broker.md` |

**Inte provat:** riktig dator och Sculpts eget skrivbord.
