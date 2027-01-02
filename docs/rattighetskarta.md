# Rättighetskarta

*Version 1.7 · Senast ändrad 2027-01-02 · Gäller när projektägaren har godkänt den. Hör till reglerna R1 och R17. En ändring som ger någon mer rätt kräver ett skäl i samma pull request. **Regelkontrollen läser tabellerna** (`manual/regelkontroll.md`) och blir röd när något är mer eller mindre än de säger, så behåll deras form. Vad programmen får står inte på något annat ställe.*

**Kartan svarar på en fråga: vad kan varje program nå?** Det som inte står här finns inte. Namnen är de som används i konfigurationen.

| Fråga | Svaret står i |
|---|---|
| Vad kan programmet nå? | Den här kartan |
| Hur får det använda det: filer, meddelanden, omstart, gränser? | `kontrakt.md` |
| Vad lovar vi, och hur testas det? | `regler.md` |
| Sidokanaler, det som syns på skärmen, fel i kärnan och drivrutinerna | Ingår inte. Se *Det här omfattas inte*, sist |

```
yttre init (Genode)
├─ kärnan, timer, nitpicker, drivrutiner                Genodes delar, se sist
├─ disk          gör en disk av avbilden med mappen     Genodes
├─ documents     filservern: läser filerna på den       Genodes
└─ inner            en egen init. Startar om broker och viewer om de slutar svara
   ├─ broker        förmedlaren: når mappen, lånar ut en kopia och tar tillbaka den
   ├─ picker        filväljaren: visar namnen och tar emot användarens klick
   ├─ picker_font   typsnitt till filväljaren
   ├─ viewer        visaren: visar filen. INTE BETRODD
   └─ viewer_font   typsnitt till visaren
```

## Grunden

Varje program får sina egna programfiler (`ROM`, var och en med namn), sin egen `config`, eget minne (`PD`), egna trådar (`CPU`) och en egen logg (`LOG`). Kopplingen pekar ut just den sessionen, så ett program kan inte öppna någon annans.

## Utöver grunden

| Program | Tjänst | Frågar efter | Från | Antal | Vad det ger | Varför |
|---|---|---|---|---|---|---|
| viewer | ROM | `file` | broker | 1 | Läsa den lånade kopian | Filen ska visas |
| viewer | Gui | allt | nitpicker | 1 | Eget fönster, och muspekaren över det. Inga klick och inget hjul | Visa, och bläddra genom att peka |
| viewer | File_system | `font` … | viewer_font | 1 | Läsa typsnitt | Dialogbiblioteket |
| viewer | Timer | allt | timer | 4 | Klocka | Visaren har en, dialogbiblioteket två och hjälpprogrammet en |
| viewer | PD, CPU, LOG | `view` | kärnan | 1 | Ett hjälpprogram, `menu_view` | Dialogbiblioteket |
| broker | File_system | `documents` | documents | 1 | Läsa i ett filsystem som bara är mappen | Kopiera filen |
| broker | Timer | allt | timer | 1 | Klocka | Ta tillbaka i tid |
| inner | Timer | inget namn | timer | 1 | Klocka | Märka när ett program slutat svara |

**Så läses kolumnerna**

- **Frågar efter** är namnet som programmet måste använda. Med ett annat namn blir svaret nej. *Allt* betyder att programmet får använda vilket namn det vill. `font` … betyder att namnet börjar så, och att resten är en mapp som programmet väljer.
- **Den som svarar får alltid höra programmets eget namn,** som systemet skriver dit. Ett program kan alltså aldrig utge sig för att vara ett annat, vad det än frågar efter.
- **Från** är programmet som svarar. *Kärnan* betyder Genodes kärna. `documents` är namnet på filservern, och också ordet som förmedlaren använder när den frågar efter mappen.
- **Antal** är hur många sessioner programmet har samtidigt. Kontrollen blir röd vid fler. **Genode hindrar det inte:** en övertagen visare kan öppna fler fönster och klockor tills dess minne är slut. Den får inget mer av det, bara fler av samma sort.

**Mer om raderna**

- **inner** får dela ut det som raderna ovan kräver, med just de namnen, och inget annat. Sin egen `config` får den som en fil ur startavbilden.
- **viewer** kan aldrig ändra kopian, och förlorar den när den tas tillbaka.
- **broker** kan aldrig skriva i mappen. Den erbjuder `ROM` till viewer.
- **viewer_font** får bara grunden och två typsnittsfiler, och erbjuder dem till visaren. Den får aldrig innehålla något annat, se val 4.
- **viewer** och **picker** har ingen koppling till varandra. En begäran från viewer öppnar pickers fönster, men bara genom broker.

## Programfiler

Det här är `ROM` i grunden, utom `ld.lib.so`, som alla får. Den första filen är programmet självt.

| Program | Filer |
|---|---|
| viewer | `viewer`, `dialog.lib.so`, `sandbox.lib.so`, `menu_view`, `menu_view_style.tar`, `vfs.lib.so`, `libc.lib.so`, `libm.lib.so`, `libpng.lib.so`, `zlib.lib.so` |
| viewer_font | `vfs`, `vfs.lib.so`, `vfs_ttf.lib.so`, `libc.lib.so`, `libm.lib.so`, `Vera.ttf`, `VeraMono.ttf` |
| broker | `broker` |
| inner | `init`, och filerna ovan för att dela ut dem |

## Gränser

| Program | Minne | Kapabiliteter | Turordning | Processorer | Övervakas | Underlag |
|---|---|---|---|---|---|---|
| viewer | 12M | 400 | Lägst | Bara den sista | 20 | Provat med 1 MB. 8M räcker nätt och jämnt, 7M inte. Kapabiliteter: 220 räcker |
| viewer_font | 4M | 150 | Lägst | Alla | Nej | Provat |
| broker | 3M | 120 | Vanlig | Alla | 2 | Provat med 1 MB och fyra sessioner. 2M räcker, 1900K inte. Kapabiliteter: 90 räcker, 80 inte |
| inner | 64M | 2000 | Vanlig | Alla | Nej | Uppskattat. Utan filväljaren räcker 40M och 1200 |

Minne och kapabiliteter är tak. **Processortiden har inget tak,** bara en turordning: ett program med *Lägst* får minst när andra behöver den. Se `kontrakt.md`.

**Processorer** säger vilka programmet får köra på. *Bara den sista* gäller även allt som visaren startar, och är en enda även där varje kärna i processorn räknas som två. Det är tillfälligt (BR203), se val 8.

**Övervakas** är hur många svar i rad som får utebli innan `inner` startar om programmet.

## Inställningar

Programmens egna inställningar, när de avgör något. Ett program som saknas här har inga. *För* säger vilket program inställningen gäller. *Hos* säger vad programmet ber en server om, och utan en sådan rad får ingen be om att skriva. Andra inställningar får bara vara storlekar och färger, och de räknas upp i `manual/regelkontroll.md`.

| Program | Inställning | Värde | Vad det betyder |
|---|---|---|---|
| inner | `rate_ms` | 100 | Frågar programmen tio gånger i sekunden om de lever |
| inner | `width` | 64 | Fler processorer i bredd än någon dator har, så att den sista alltid är den sista (BR203) |
| inner | `height` | 2 | Två rader, för processorer där varje kärna räknas som två (BR203) |
| broker | `take_back_after_ms` | 0 | Ingen tidsgräns för lånet. Försvinner när filväljaren är byggd |
| documents | `fs` | ext2fs | Sorten av filsystem på avbilden |
| documents | `writeable` | no | Mappen går bara att läsa (R6) |
| disk | `writeable` | no | Avbilden går bara att läsa (R6) |
| viewer | `writeable` hos viewer_font | yes | Dialogbiblioteket ber om att få skriva bland typsnitten, men får bara läsa. Typsnittsservern har ingen inställning som tillåter det |
| nitpicker | `focus` för viewer | none | Visaren får aldrig tangenter, klick eller hjul (R19) |
| nitpicker | `hover` för viewer | always | Visaren ser muspekaren över sitt fönster (BR202) |
| nitpicker | `layer` för viewer | 3 | Hur högt fönstret ligger. Filväljaren ska ligga högre (R9) |
| nitpicker | `content` för viewer | client | Skärmservern ritar det som visaren ritat |
| nitpicker | `label` för viewer | no | Skärmservern skriver inte vems fönstret är. **Ska ändras i P3,** när varje fönster ska visa det (R9) |

## Vad som får finnas, och vad ingen får

Bara de här tjänsterna får stå i raderna ovan och i tabellen för Genodes program. En ny tjänst måste alltså in här också.

| Var | Tjänster som får finnas |
|---|---|
| I `inner` | `ROM`, `PD`, `CPU`, `LOG`, `Timer`, `Gui`, `File_system` |
| Runt `inner` | `ROM`, `PD`, `CPU`, `LOG`, `Timer`, `Block`, `RM` |

Det här får inget program i `inner`, och inte heller `inner` självt, som därför inte kan dela ut det:

| Ingen får | Namn i Genode |
|---|---|
| Nätverk | `Nic`, `Uplink` |
| Skärmbild | `Capture` |
| Låtsas vara mus eller tangentbord | `Event` |
| Urklipp, och att lämna uppgifter till andra program | `Report`, `ROM clipboard` |
| USB-enheter | `Usb` |
| Avlyssning av andra program | `TRACE` |
| Hårdvara | `IO_MEM`, `IO_PORT`, `IRQ`, `Platform` |
| Egna minneskartor | `RM` |

Tangentbordet är ingen egen tjänst, utan följer med fönstret. Det stängs av med `focus`, se *Inställningar*. Att läsa andras loggar eller ändra konfigurationen finns det ingen tjänst för.

## Planerat för filväljaren (P3)

**Det här är inte byggt och jämförs inte med något.** Raderna är ett förslag, och godkänns först när de flyttas upp till tabellerna ovan.

| Planerat program | Tjänst | Frågar efter | Från | Vad det ger | Varför |
|---|---|---|---|---|---|
| picker | Picker | allt | broker | Visade namn, svara, ta tillbaka | Användarens val |
| picker | Gui | allt | nitpicker | Eget fönster överst och mus | Får inte täckas |
| picker | File_system | `font` … | picker_font | Läsa typsnitt | Dialogbiblioteket |
| picker | Timer | allt | timer | Klocka | Hindra förhastade klick |
| picker | PD, CPU, LOG | `view` | kärnan | Ett hjälpprogram, `menu_view` | Dialogbiblioteket |

| Planerat program | Minne | Kapabiliteter | Turordning | Processorer | Övervakas | Underlag |
|---|---|---|---|---|---|---|
| picker | 12M | 400 | Vanlig | Alla | Sätts i P3.3 | Uppskattat efter viewer. Sätts om i P3.1 |
| picker_font | 4M | 150 | Vanlig | Alla | Nej | Som viewer_font |

- **picker** ser aldrig innehåll eller originalnamn. Den frågar `broker`, som då erbjuder tjänsten `Picker`.
- **picker** behöver klick, till skillnad från viewer. Skärmservern släpper då även fram tangenter så länge musknappen hålls nere *(provat)*. Löses i P3.1.
- *Raderna för typsnitt och `view` utgår om filväljaren kan rita utan dialogbiblioteket (BR197).*

---

# Bakgrund till kartan

## Om ett program tas över

| Program | Angriparen kan | Men inte | Det som hindrar |
|---|---|---|---|
| viewer | Läsa den lånade filen, rita vad som helst i sitt eget fönster och då försöka lura användaren att välja fel fil | Ändra filen, behålla den efter återtagandet, nå andra filer, skicka något ut från datorn, få veta vad filerna heter | Kärnan och kopplingarna. Mot att bli lurad hjälper bara att fönstret är märkt (R9) och att picker visar vad som är utlånat (R18) |
| broker | Läsa allt i mappen, ge det till viewer och skicka fel namn till picker | Nå något utanför mappen, ändra i den, visa något, skicka något ut från datorn | Filsystemet innehåller bara mappen. Picker kontrollerar det den får |
| picker | Se alla visade namn, välja fil åt användaren och dölja vad som är utlånat | Läsa innehållet, skicka något ut från datorn | Inget hindrar ett falskt val. Därför ska picker vara liten |
| viewer_font, picker_font | Visa fel bokstäver i sitt eget program | Läsa filer. De har ingen koppling till något filsystem, utan *är* servern | Kopplingarna |
| inner | Allt som raderna ovan kan, tillsammans | Skriva i mappen, nå nätverk, hårdvara eller resten av disken | Den yttre init ger den bara det som raderna i kartan kräver. Dess konfiguration ligger i startavbilden och går inte att skriva i |

## Valen

1. **Kopian förseglas (`seal`), i stället för att förmedlaren får `RM`** (BR195). Kärnan ger då bara läsrätt till alla som får minnet, och det går inte att ångra. Det är ett enda anrop och ingen ny rättighet.
2. **En typsnittsserver per program.** Genodes dialogbibliotek hämtar typsnitt genom `File_system`. Visaren ska inte dela server med den betrodda filväljaren, eftersom den då kanske kan störa den (R13).
3. **Servern ser ett namn som vi har skrivit, aldrig ett som programmet valt.** Kopplingen skriver över det. Undantaget är vilken mapp programmet ber typsnittsservern om.
4. **Typsnitt räknas inte som användarens filer** (R2, BR196). Tjänsten heter `File_system`, men servern har bara typsnitt. Mappen i den räknas inte som en gräns, av samma skäl som i val 6. Skyddet är att inget annat än typsnitt finns där.
5. **C-biblioteket ska inte in i filväljaren** (BR197). Dialogbiblioteket ritar med `menu_view`, som avgör vilken rad musen pekar på och drar in C-biblioteket. Före P3.1 provas om filväljaren kan rita listan själv.
6. **Mappen är ett eget filsystem,** inte en mapp i ett större (BR198). Det ligger som en avbild i en fil. En mapp i ett större filsystem är ingen säker gräns, eftersom länkar leder ut ur den *(provat)*. I ett eget finns inget utanför.
7. **Visaren får lägst processortid** (BR199). Kärnan delar tiden per tråd, så ett program med många trådar tränger annars undan de andra *(provat)*.

8. **Visaren får bara en processor, den sista** (BR203). Skälet är ett fel i Genode som inte är utrett (#6034), där datorn kan frysa när ett program har trådar på flera. Den sista är aldrig samma som förmedlarens, utom på en dator med en enda. Platsen anges i ett rutnät med 64 kolumner och två rader, som Genodes kärna krymper till det verkliga. **Ändra inte platsen utan att fråga projektägaren:** låset är bara provat där.

## Genodes program runt `inner`

Samma sorts tabeller som ovan, så att regelkontrollen kan visa att inget annat än `documents` når disken, och inget annat än `disk` når avbilden. `timer` får bara grunden, eftersom klockan i den här kärnan inte behöver någon hårdvara *(provat)*. Här skriver Genode programmets namn först i det som servern får höra, och resten är det som programmet frågat efter.

| Program | Tjänst | Frågar efter | Från | Antal | Vad det ger | Varför |
|---|---|---|---|---|---|---|
| nitpicker | Timer | allt | timer | 1 | Klocka | Rita i jämn takt |
| disk | ROM | `folder.raw` | kärnan | 1 | Avbilden med mappen | Göra en disk av den |
| documents | Block | allt | disk | 1 | Läsa disken | Läsa filerna |
| documents | Timer | allt | timer | 1 | Klocka | Filservern |
| documents | RM | allt | kärnan | 1 | Egna minneskartor | Delen från NetBSD startar inte utan |

| Program | Filer |
|---|---|
| timer | `timer` |
| nitpicker | `nitpicker` |
| disk | `vfs_block`, `vfs.lib.so` |
| documents | `vfs`, `vfs.lib.so`, `vfs_rump.lib.so`, `rump.lib.so`, `rump_fs.lib.so` |

| Program | Minne | Kapabiliteter | Turordning | Processorer | Övervakas | Underlag |
|---|---|---|---|---|---|---|
| timer | 4M | 120 | Vanlig | Alla | Nej | Provat |
| nitpicker | 12M | 300 | Vanlig | Alla | Nej | Provat |
| disk | 8M | 200 | Vanlig | Alla | Nej | Provat |
| documents | 32M | 300 | Vanlig | Alla | Nej | Provat |

**Bara i testerna** finns `desk`, som spelar skärm, mus och tangentbord i stället för drivrutinerna. Det är det enda program som får `Capture` och `Event`. Det ska aldrig finnas i ett riktigt system, där drivrutinerna för skärm och tangentbord får dem i stället. Kontrollen går att köra utan de här tabellerna och blir då röd om `desk` är med.

| Testprogram | Tjänst | Frågar efter | Från | Antal | Vad det ger | Varför |
|---|---|---|---|---|---|---|
| desk | Capture, Event | allt | nitpicker | 1 | Se bilden, och skicka mus och tangenter | Spela skärm, mus och tangentbord |
| desk | Timer | allt | timer | 1 | Klocka | Vänta mellan stegen |

| Testprogram | Filer |
|---|---|
| desk | `test-desk` |

## Genodes delar som vi måste lita på

| Del | Når |
|---|---|
| Kärnan och yttre init | Allt |
| nitpicker | Alla fönster, all inmatning |
| Drivrutiner för skärm, mus och tangentbord | Sin hårdvara |
| `documents`, filservern (`vfs` med `vfs_rump`) | Disken från `disk`, och egna minneskartor (`RM`). Den håller förmedlaren till läsning. Innehåller kod från NetBSD för ext2 |
| `disk` (`vfs_block`), och det som avbilden ligger på | Avbilden med mappen. Förmedlaren når ingen av dem |
| timer | Klockan |

## Provat 2027-01-01 med regelkontrollen, i QEMU på Genodes egen kärna

Kartan jämförs nu med konfigurationen och med det som Genode rapporterar under drift, i varje körning av `./test 2`. Första gången hittade den fem saker, och alla är rättade:

- **`timer` fick öppna minne och trådar under valfritt namn.** Nu bara sina egna.
- **`inner` fick öppna fönster och klockor under valfritt namn.** Nu bara för de program som står i kartan.
- **`timer` hade rätt till hårdvara** (`IO_PORT`, `IO_MEM`, `IRQ`) som den aldrig använder. Borttaget.
- **`documents` hade C-biblioteket** utan att ladda det. Borttaget.
- **`inner` har en egen klocka,** som saknades i kartan. Införd.

**Samma dag, efter projektägarens frågor om upplägget (1.6):** varje ord i konfigurationen och varje cell i kartan ändrades maskinellt, ett i taget. Då syntes att kontrollen inte märkte allt. Den kände inte igen alla förbud i kartan, en del krav stod bara i dess kod, och okända ord i programmens inställningar gick igenom. Allt det är rättat, och provet är nu fast. Inget program hade fått för mycket.

**2027-01-02, efter projektägarens granskning med en annan AI-modell (1.7):** en ny rad i *Inställningar*, om att visarens dialogbibliotek ber om att få skriva hos typsnittsservern. Det har det gjort hela tiden, och fått nej. Kontrollen jämförde inte det som programmen ber om, bara vem de frågar. Nu gör den det.

Visarens alla trådar, även hjälpprogrammets, ligger på den sista processorn och har lägst ordning, enligt kärnan själv.

## Provat 2026-12-31 med den riktiga förmedlaren, i QEMU på Genodes egen kärna

Allt är fasta test, och gränserna för minne och kapabiliteter läses ur tabellen ovan.

- **Hela P2 tillsammans:** förmedlaren, visaren, typsnittsservern och mappen på en ext2-avbild. Texten läses ur bilden av skärmen.
- **Visaren når bara filen.** Grannfilen, disken, avbilden och filservern nekas. Tvillingen har en koppling till, och kan läsa grannfilen.
- **Förmedlaren når bara mappen.** Ett program i dess ställe kan inte skriva, skapa, byta namn eller ta bort. Länkar ut ur mappen leder ingenstans.
- **En processor:** visaren och ett hjälpprogram i den, med två processorer och med två per kärna.

## Provat 2026-12-30, i QEMU på Genodes egen kärna

- **Formen,** med `inner`, `viewer_font`, testprogrammet `lender` som förmedlare och Genodes eget textprogram som visare. Filen visades. Genodes egen rapport under drift visade inga andra kopplingar än kartans och testprogrammets egna.
- **Varje rad för visaren behövs.** Utan någon av dem visades ingenting. *Provat utan `inner`.*
- **Inga tangenter:** med `focus: none` når ingen tangent visaren, med `focus: click` gör de det. Fast test i `./test 2`, även med musknappen nedtryckt i fönstret.
- **Den riktiga visaren** (P2.2), med kartans kopplingar och gränser och en fil på 1 MB. Fast test.
- **Typsnittsservern** går inte att ändra. Fast test.
- **Förseglingen** är ett fast test i `./test 2`, med en och två processorkärnor.
- **Mappen som eget filsystem,** med en ext2-disk: länkar och omvägar leder ingenstans, och skrivning nekas.

**Inte provat:** filväljarens rader, vad som händer om `inner` själv kraschar, Sculpt och riktig dator.

## Det här omfattas inte

- **Sidokanaler:** svarstider och processorbelastning. Visaren och filväljaren delar kärna, klocka och skärmserver, och kan märka av varandra.
- **Det som syns på skärmen:** någon som tittar, fotar eller skriver av.
- **Fel under oss:** Genodes kärna, drivrutiner, processorn och firmware.
- **Användarens val:** kartan hindrar inte någon från att välja fel fil.
