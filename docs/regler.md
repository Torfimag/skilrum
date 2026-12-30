# Regler

*Version 2.5 · Senast ändrad 2026-12-30 · Godkänd av projektägaren. En regel ändras bara med projektägarens godkännande. Kan en regel inte uppfyllas skrivs det här, den tas inte bort i tysthet.*

*Varje test har regelns nummer i sitt namn, t.ex. `r10_…`. Kolumnen "Från" anger milstolpen då testet senast ska finnas. `./test 1` läser tabellerna nedan, så behåll deras form.*

Antal regler: 19

## Vad vi lovar

1. **En fil.** En övertagen visare kan bara läsa den fil som användaren valt.
2. **Ta tillbaka.** Efter återkallning kan den inte läsa mer ur filen.
3. **Inga vägar ut.** Den har ingen annan väg ut än sitt eget fönster.

**Vi lovar inte** att visaren glömmer eller håller hemligt det den redan läst.

**Utgångspunkt:** angriparen styr allt visaren gör, från start. Våra övriga komponenter är inte övertagna, men får ändå bara det de behöver (R17).

## Vad visaren får

| Nr | Regel | Så testas den | Från |
|---|---|---|---|
| R1 | Rättighetskartan listar allt som varje egen komponent får: tjänster, inmatning och minnesgräns. Det som inte står där finns inte. Varje program får bara skriva i sin egen loggsession | Skript jämför karta, konfiguration och det Genode rapporterar medan systemet kör, och underkänner en öppen loggkoppling | P2 |
| R2 | Visaren får bara innehållet i den valda filen. Den har aldrig en koppling till användarens filer och kan inte ändra filen | Två grannfiler med unik text. Visaren försöker nå dem och filsystemet | P2 |
| R3 | Visaren har ingen väg ut utom sitt eget fönster. Dess logg stannar på datorn. Den kan inte läsa någon logg och inte skriva i någon annans namn | Ett försök per väg mot en attrapp. Den unika texten får inte finnas i något som lämnar visaren | P2 |
| R19 | Visaren får inga tangenttryckningar | Skriv en slumpad text, både när visaren är aktiv och när den inte är det | P2 |

## När användaren väljer fil

| Nr | Regel | Så testas den | Från |
|---|---|---|---|
| R4 | Bara användarens bekräftelse i filväljaren ger en rätt, till exakt en fil. Visarens begäran innehåller inga uppgifter alls | Begäran med namn, mapp, filter, text eller konstig etikett ändrar ingenting | P3 |
| R5 | Visaren får bara veta "beviljad", "inte beviljad" eller "återtagen", samt innehåll och storlek. Aldrig namn, sökväg, tid eller skäl. Skälet till ett nej visas bara för användaren, i filväljaren | Jämför svaren byte för byte vid avbrott, tidsgräns, saknad fil, för stor fil och fel. "Återtagen" ser alltid likadant ut | P3 |
| R6 | Filen kopieras när användaren bekräftat, och rätten gäller den färdiga kopian, högst 1 MB. Länkar följs aldrig. Bara förmedlaren når mappen, och bara för läsning | Ändra och byt ut filen efteråt. Försök välja en länk och en fil på över 1 MB. Varje annan komponent försöker nå mappen, och förmedlaren försöker skriva i den | P3 |
| R7 | Ett filnamn är bara data. Det skrivs aldrig in i en konfiguration, en etikett eller ett kommando | Fuzzning med radbrytning, `\|`, `..` och konfigurationstext | P3 |
| R8 | Filnamn visas utan att vilseleda. Styrtecken, osynliga tecken, tecken som vänder skrivriktningen och tecken som typsnittet saknar syns som koder. Avkortade namn märks tydligt, och ett avkortat namn går aldrig att välja | Fast lista med kända trick och med tecken utan bild i typsnittet, automatiskt. Försök välja ett avkortat namn | P3 |
| R9 | Filväljaren ligger alltid överst medan den är öppen. Visaren kan inte täcka den, ta fokus eller läsa av den. Varje fönster visar vem det tillhör | Visaren försöker täcka och ta fokus just när användaren klickar. En människa bedömer en härmad filväljare | P3 |
| R16 | Ett godkännande gäller en gång, för den begäran och den visare som frågade | Starta om visaren medan filväljaren är öppen. Skicka om ett gammalt svar | P3 |

## När rätten tas tillbaka

| Nr | Regel | Så testas den | Från |
|---|---|---|---|
| R10 | Visaren får beskedet "återtagen" och har sedan en fast tid på sig, högst en sekund. Återkallningen väntar aldrig på visaren. Användaren ser "borttagen" först när minnet är frigjort och alla sessioner är stängda. Därefter lyckas ingen läsning, inte heller ur minne som redan var öppet | Vid bestämda punkter och 1 000 gånger vid slumpad tid, även med en visare som struntar i beskedet. Bara på Genodes egen kärna | P3 |
| R11 | Inga rätter sparas. Efter omstart av visaren, förmedlaren eller datorn är inget utdelat | Starta om var och en på riktigt. Försök läsa | P3 |
| R18 | Användaren ser alltid i ett betrott fönster vilken fil som är utdelad och till vem, och kan ta bort rätten där | Jämför fönstret med det förmedlaren faktiskt har delat ut | P3 |

## När något går fel eller någon bråkar

| Nr | Regel | Så testas den | Från |
|---|---|---|---|
| R12 | Inget meddelande, och ingen följd av korrekta meddelanden, kan krascha en betrodd komponent eller skapa en rätt | Fuzzning vid gränsen mellan C++ och Rust. Alla ordningsföljder mot den riktiga Rust-logiken | P3 |
| R13 | Visaren har en fast minnesgräns och en begäran åt gången. Efter ett avbrott måste den vänta innan filväljaren öppnas igen | Tusentals begäranden. Andra program svarar som vanligt, och användaren blir inte överöst med frågor | P3 |
| R14 | Vid fel, tidsgräns, krasch eller oklart läge ges ingen rätt, och allt som hör till begäran stängs | Avbryt varje steg i filvalet | P3 |
| R15 | Varje nekat försök räknas av någon annan än visaren, och visaren kan inte sänka antalet. Vid för många försök stoppas visaren, inte filförmedlingen | Testledaren räknar själv och jämför, även vid en storm av försök | P4 |
| R17 | Även betrodda delar har gränser. Filväljaren ser namn men inte innehåll. Förmedlaren har ingen väg ut. Ingen kan ändra kopplingarna medan systemet kör. En komponent får startas om, men bara med oförändrade kopplingar | Rättighetskartan (R1) omfattar alla komponenter och är densamma före och efter en omstart | P2–P3 |

## Kända begränsningar

- Visaren kan behålla och visa det den redan läst.
- Fel i Genodes kärna, drivrutiner eller firmware kan bryta alla regler.
- Dolda kanaler, som svarstider och processoranvändning, omfattas inte.
- Användaren kan övertalas att välja fel fil.
- Bokstäver som liknar varandra i olika alfabet går inte att avslöja säkert i ett filnamn.
- Byts filen efter att listan visats men innan kopian är klar kan fel innehåll följa med. Skyddet är att ingen annan kan skriva i mappen (R6). Att hålla filen öppen skyddar inte, eftersom Genodes filserver följer namnet och inte filen (provat 2026-12-29).
- Visaren kan skapa falska rader i loggen genom etiketten den väljer. Antalet nekade försök kan därför bli för högt, men inte för lågt.
- R19 bygger på en inställning i Genodes skärmserver. Den är prövad (2026-12-30), men samma inställning stänger även av klick och mushjul för visaren. Användaren bläddrar därför genom att peka med muspekaren på fönstrets över- eller underkant.
