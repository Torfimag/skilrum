# Kontraktet för förmedlaren

*Version 1.4 · Senast ändrad 2027-01-02 · Gränserna är godkända av projektägaren 2026-12-30 (BR198, BR199). Två tider i avsnitt 4 är nya i 1.3 och godkända 2026-12-31. I 1.4 är bara läget för en rad i avsnitt 1 rättat. Reglerna i `regler.md` går före. `rattighetskarta.md` säger vad varje program når. Det här säger hur det får användas.*

Läget för varje rad:
- **Provat:** kört på Genodes egen kärna i QEMU, med den riktiga förmedlaren.
- **Provat med `lender`:** samma sak, men med ett testprogram i förmedlarens ställe.
- **Logik:** prövat i Rust-logiken, i alla ordningsföljder.
- **Krav:** ska byggas och testas i det steg som står.

## 1. Filen

| Fråga | Svar | Regel | Läge |
|---|---|---|---|
| Vilka filer kan väljas? | Bara vanliga filer som ligger direkt i mappen. Inga länkar. Inga undermappar, men det är en förenkling i POC:en och ingen säkerhetsgräns. Se avsnitt 7 | R6 | Provat, med en förbestämd fil. Listan: krav P3.1 |
| Var går mappens gräns? | Mappen, med allt under den, är ett eget filsystem. Det ligger som en avbild i en fil. Utanför finns inget att nå, inte ens för en övertagen förmedlare | R6 | Provat, för läsning och med avbilden i minnet. Avbild på en riktig disk: krav P4.4 |
| Kan en länk leda ut? | Inte ur ett eget filsystem. Förmedlaren öppnar dessutom aldrig en länk, inte heller en som pekar inom mappen | R6 | Provat |
| Vilka filtyper? | Alla. Förmedlaren tittar aldrig på innehållet eller på filändelsen. En lista över tillåtna ändelser skyddar inte, eftersom namnet inte säger vad filen innehåller | R17 | Provat, med slumpade byte |
| Hur stor får den vara? | Högst 1 MB (1 048 576 byte), oavsett hur mycket minne som finns. Storleken kontrolleras innan något minne begärs | R6 | Provat, på byten när |
| Tomma filer? | En fil på 0 byte visas som tom och öppnas aldrig. Specialfiler, som rör, ser ut som tomma filer i listan *(provat)* | R14 | Öppnas aldrig: provat. Visas som tom: krav P3.1 |
| Räcker minnet? | Kontrolleras före kopian. Räcker det inte får visaren nej | R14 | Provat |
| Om filen ändras under kopieringen? | Kopieringen avbryts om storlek eller ändringstid skiljer sig från listan, före eller efter, eller om antalet lästa byte inte är exakt storleken | R6 | Före och efter läsningen: provat, med en filserver som ljuger. Jämförelsen med listan: krav P3.2 |
| Om den försvinner under kopieringen? | Samma sak: ingen kopia, och visaren får nej | R14 | Provat, med en filserver som ljuger. Riktig fil: krav P3.2 |
| Kan en halv kopia lånas ut? | Nej. Logiken lånar bara ut det som skalet sagt är helt | R14 | Logik, provat |
| Hur vet visaren exakt storlek? | Kopian börjar med version, som är 1, och längd. De är fyra byte var, med den lägsta först. Sedan kommer filen. Genode visar annars bara hela sidor om 4 kB | R5 | Provat |
| Kan filen ändras medan den visas? | Originalet kan det, men inte kopian. Den är förseglad | R2, R6 | Provat |
| Långa och felaktiga namn? | Visas hela, med koder för det som inte går att visa. Ett avkortat namn går aldrig att välja. Utan visningsbart namn räknas filen men visas inte | R7, R8 | Logik |
| Många filer i mappen? | Högst 500 rader. Finns det fler sägs hur många som inte visas | R13 | Krav P3.1 |

Ett specialgjort innehåll når bara visaren, som är isolerad av just det skälet.

## 2. Meddelanden

Det som inte står här får inte skickas. Den som tar emot kontrollerar, även när avsändaren är betrodd.

| Från | Till | Får skicka | Aldrig | Mottagaren kontrollerar |
|---|---|---|---|---|
| viewer | broker | En begäran, som är att öppna sessionen. Hämta kopian. Be om att få besked. Stänga | Namn, mapp, filter eller annan uppgift (R4) | Högst fyra sessioner. En begäran åt gången |
| broker | viewer | Kopian, en gång. Beskedet "återtagen" | Namn, tid, skäl eller nummer (R5) | Storleken, innan den läser |
| broker | picker | Listans nummer. Rader med sort, radnummer och visad text. Hur många filer som inte visas. Skälet till ett nej. Vad som är utlånat | Innehåll, originalnamn, nummer på visare eller begäran | Högst 500 rader, högst 762 byte per rad, bara tecken som får visas, bara sorter den känner till |
| picker | broker | Ett av: listans nummer och ett radnummer, eller avbryt. Senare: ta tillbaka | Text | Att listan är den som visas nu, att raden finns och är en fil, och att begäran är den som pågår. Ett svar per begäran (R16) |
| viewer | picker | Inget. Ingen koppling finns | – | – |

**Radens sort** är alltid *fil* i POC:en. *Mapp* kommer senare. En rad av okänd sort visas inte och går inte att välja.

**Listans nummer** börjar på 1 för varje begäran och ökar när en ny lista visas. I POC:en finns bara en lista per begäran. Numret säger inget om visaren eller begäran. *Krav P3.1, med test: ett svar med fel listnummer eller okänd sort ger ingen rätt (R12, R16).*

**Indirekta vägar:**
- En begäran från viewer öppnar pickers fönster. Därför måste viewer vänta efter ett avbrott (R13).
- viewer och picker delar klocka, skärmserver och processor. Därigenom kan de märka av varandra. Det omfattas inte av skyddet.

## 3. Vad en tjänst tillåter

Att nå en tjänst är inte att få använda den hur som helst. Här står gränsen, och vem som sätter den.

| Tjänst | Programmet får | Gränsen sätts av |
|---|---|---|
| ROM `file` | Läsa kopian, en per ja, tills den tas tillbaka | broker och kärnan |
| Gui | Skapa, flytta och stänga egna fönster i sitt lager, och rita i dem. Se muspekaren över dem, och skärmens storlek. Inga tangenter, inget av andras fönster. Visaren får inte heller klick eller hjul | nitpickers konfiguration |
| File_system `font` | Lista och läsa allt i servern, som bara är typsnitt | viewer_font, picker_font |
| File_system `documents` | Lista, se storlek och tid, läsa | Filservern |
| Picker | Det som står i avsnitt 2 | broker |
| Timer | Fråga om tiden och bli väckt, hur ofta som helst | **Ingen gräns** |
| PD | Minne och kapabiliteter upp till taket i kartan | Kärnan |
| CPU | Så många trådar som ryms i minnet. Visaren bara på en enda processor (BR203) | Processorn: konfigurationen. Tiden: **inget tak,** bara ordning. Se avsnitt 5 |

## 4. Livscykel

När tiden är ute är det **åtkomsten** som upphör. Kärnan tar bort minnet ur visaren, oavsett om den fått eller brytt sig om beskedet.

| Händelse | Vad som händer | Läge |
|---|---|---|
| Användaren tar tillbaka filen | viewer får besked och 500 ms, sedan är minnet borta | Provat |
| viewer avslutar sig | Lånet tas tillbaka direkt | Provat |
| viewer kraschar eller hänger sig | `inner` märker det, startar om viewer, och lånet tas tillbaka. **Tar 2,2 s.** Var 0,4 med testprogrammet, men en visare svarar inte medan den väntar på att filen kopieras, och får därför längre tid på sig | Provat |
| viewer frågar igen efter en krasch | Den nya måste vänta som efter ett avbrott (R13), så att en krasch i en slinga inte ger ett fönster i sekunden | Krav P3.1, när det finns ett fönster |
| broker kraschar eller hänger sig | `inner` startar om den. viewer kan läsa i högst 0,8 s till. Inga gamla lån återkommer | Provat med `lender`. Den riktiga: krav P3.4 |
| broker avslutar sig | Får inte ske. Då startas inte viewer om. Den slutar svara i stället | Provat med `lender` |
| Filservern slutar svara | **broker väntar högst 1 s på varje del av filen.** Sedan tar den tillbaka allt och slutar svara, och `inner` startar om den och viewer | Provat |
| Filservern svarar på något annat än det som frågades, eller logiken ger broker en order som inte kan stämma | Samma sak: broker tar tillbaka allt och slutar svara, och `inner` startar om den och viewer. `manual/broker.md` har hela listan | Provat |
| Filen ändras medan den kopieras | viewer får nej. Det som jämförs är sort, storlek och ändringstid | Provat med en filserver som ljuger. Någon som skriver på riktigt: krav P3.2 |
| Filservern är inte igång än | broker väntar. Den ber `inner` att inte fråga om den lever förrän mappen går att nå. Inget kan vara utlånat innan dess | Provat |
| picker avslutas, kraschar eller hänger sig | Ett pågående val blir nej. En utlånad fil tas tillbaka, eftersom användaren inte längre kan se den (R18) | Krav P3.3 |
| `inner` kraschar | **Inte löst.** Ingen startar om den, eftersom yttre init saknar klocka. Programmen får inga nya rättigheter, men omstarterna ovan slutar fungera. Vägen ut är att starta om datorn | Inte provat |
| Datorn startas om | Inget är utlånat. Inga rätter sparas (R11) | Krav P3.4 |

En viewer som svarar på hjärtslagen men vägrar släppa filen är ett angrepp, inte en krasch. Då gäller första raden.

## 5. Resurser utöver minnet

| Program | Processor | Övriga tak |
|---|---|---|
| viewer | Lägst | En fil på högst 1 MB |
| broker | Vanlig | Ett lån i taget, fyra sessioner, 500 namn |
| picker | Vanlig | 500 rader, ett öppet val |
| viewer_font | Lägst | Två typsnittsfiler, en klient |
| picker_font | Vanlig | Två typsnittsfiler, en klient |

Mätt i QEMU, med en visare som försöker ta all processortid:
- **Återtagandet håller tiden.** 502–504 ms med den riktiga förmedlaren, även med 64 trådar som ropar på den oavbrutet.
- **Andras arbete blir tio gånger långsammare** om visaren har samma ordning som de: 19 ms blev 194–207. Med *Lägst* blev det 21–28.

## 6. Logg

- **broker** loggar vad som händer: begärd, vald, nekad, utlånad, återtagen, borttagen. Med nummer, aldrig med filnamn eller innehåll.
- **picker** loggar aldrig ett filnamn. Ett namn med radbrytning kunde annars bli en egen rad (R7).
- **viewer** kan skriva vad som helst i sin egen logg. Den stannar på datorn (R3), och inget den skriver räknas som bevis.
- **Skälet till ett nej** visas för användaren i picker och står i brokers logg. viewer får bara veta nej.

## 7. Förberett för senare

POC:en har en enda mapp utan undermappar. Inget här ska behöva skrivas om när det blir fler *(förslag, BR200)*:

| Senare | Så passar det | Förberett nu |
|---|---|---|
| Undermappar | De ligger inne i samma filsystem, så gränsen är densamma. Uppåt och åt sidan finns inget | Radens sort. Listans nummer, så att ett klick på rad 3 aldrig gäller rad 3 i en mapp som just öppnats |
| Fler domäner | Ett eget filsystem och en egen förmedlare per domän. Ingen förmedlare når två | Logiken känner varken till namn eller mappar |
| En hel undermapp till ett program | Den ligger inne i domänen, så där räcker inte ett eget filsystem. Varje väg måste kontrolleras av en egen del | Inget. Kommer efter 1.0 |
