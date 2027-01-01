# Rättighetskarta

*Version 1.5 · Senast ändrad 2027-01-01 · Gäller när projektägaren har godkänt den. Hör till reglerna R1 och R17. En ändring som ger någon mer rätt kräver ett skäl i samma pull request. **Regelkontrollen läser tabellerna** (`manual/regelkontroll.md`) och blir röd när något är mer eller mindre än de säger, så behåll deras form.*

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

| Program | Tjänst | Namn | Från | Vad det ger | Varför | Steg |
|---|---|---|---|---|---|---|
| viewer | ROM | file | broker | Läsa den lånade kopian | Filen ska visas | P2 |
| viewer | Gui | viewer | nitpicker | Eget fönster, och muspekaren över det. Inga klick och inget hjul | Visa, och bläddra genom att peka | P2 |
| viewer | File_system | font | viewer_font | Läsa typsnitt | Dialogbiblioteket | P2 |
| viewer | Timer | viewer | timer | Klocka | Dialogbiblioteket | P2 |
| viewer | PD, CPU, LOG | view | kärnan | Ett hjälpprogram, `menu_view` | Dialogbiblioteket | P2 |
| broker | File_system | documents | documents | Läsa i ett filsystem som bara är mappen | Kopiera filen | P2 |
| broker | Timer | broker | timer | Klocka | Ta tillbaka i tid | P2 |
| picker | Picker | picker | broker | Visade namn, svara, ta tillbaka | Användarens val | P3 |
| picker | Gui | picker | nitpicker | Eget fönster överst och mus | Får inte täckas | P3 |
| picker | File_system | font | picker_font | Läsa typsnitt | Dialogbiblioteket | P3 |
| picker | Timer | picker | timer | Klocka | Hindra förhastade klick | P3 |
| picker | PD, CPU, LOG | view | kärnan | Ett hjälpprogram, `menu_view` | Dialogbiblioteket | P3 |
| inner | Timer | inner | timer | Klocka | Märka när ett program slutat svara | P2 |
| inner | ROM, PD, CPU, LOG, Timer, Gui, File_system | bara namnen ovan | yttre init | Det som raderna ovan kräver | Dela ut, starta om | P2 |

- **viewer** kan aldrig ändra kopian, och förlorar den när den tas tillbaka.
- **broker** kan aldrig skriva i mappen. Den erbjuder `ROM` till viewer och `Picker` till picker.
- **picker** ser aldrig innehåll eller originalnamn.
- **viewer_font** och **picker_font** får bara grunden och två typsnittsfiler, och erbjuder dem till var sitt program. De får aldrig innehålla något annat, se val 4.
- **picker** behöver klick, till skillnad från viewer. Skärmservern släpper då även fram tangenter så länge musknappen hålls nere *(provat)*. Löses i P3.1.
- **viewer** och **picker** har ingen koppling till varandra. En begäran från viewer öppnar pickers fönster, men bara genom broker.
- *Raderna för typsnitt och `view` i picker utgår om den kan rita utan dialogbiblioteket (BR197).*

## Programfiler

Det här är `ROM` i grunden, utom `ld.lib.so`, som alla får. Den första filen är programmet självt.

| Program | Filer |
|---|---|
| viewer | `viewer`, `dialog.lib.so`, `sandbox.lib.so`, `menu_view`, `menu_view_style.tar`, `vfs.lib.so`, `libc.lib.so`, `libm.lib.so`, `libpng.lib.so`, `zlib.lib.so` |
| viewer_font | `vfs`, `vfs.lib.so`, `vfs_ttf.lib.so`, `libc.lib.so`, `libm.lib.so`, `Vera.ttf`, `VeraMono.ttf` |
| broker | `broker` |
| inner | `init`, och filerna ovan för att dela ut dem |

## Gränser

| Program | Minne | Kapabiliteter | Processor | Kärna | Övervakas | Underlag |
|---|---|---|---|---|---|---|
| viewer | 12M | 400 | Lägst | Bara den sista | 20 | Provat med 1 MB. 8M räcker nätt och jämnt, 7M inte. Kapabiliteter: 220 räcker |
| viewer_font | 4M | 150 | Lägst | Alla | Nej | Provat |
| broker | 3M | 120 | Vanlig | Alla | 2 | Provat med 1 MB och fyra sessioner. 2M räcker, 1900K inte. Kapabiliteter: 90 räcker, 80 inte |
| picker | 12M | 400 | Vanlig | Alla | Sätts i P3.3 | Uppskattat efter viewer. Sätts om i P3.1 |
| picker_font | 4M | 150 | Vanlig | Alla | Nej | Som viewer_font |
| inner | 64M | 2000 | Vanlig | Alla | Nej | Uppskattat. Utan filväljaren räcker 40M och 1200 |

Minne och kapabiliteter är tak. **Processorn har inget tak,** bara en ordning: ett program med *Lägst* får minst när andra behöver den. Se `kontrakt.md`.

**Kärna** säger vilka processorer programmet får köra på. *Bara den sista* gäller även allt som visaren startar, och är en enda även där varje kärna räknas som två. Det är tillfälligt (BR203), se val 8.

**Övervakas** är hur många svar i rad som får utebli innan `inner` startar om programmet. Den frågar tio gånger i sekunden.

## Vad ingen av dem får

Tangentbord, nätverk, urklipp, skärmbild, andras loggar, avlyssning (`TRACE`), hårdvara (`IO_MEM`, `IO_PORT`, `IRQ`), egna minneskartor (`RM`) eller att ändra konfigurationen. `inner` har dem inte heller och kan därför inte dela ut dem.

---

# Bakgrund till kartan

## Om ett program tas över

| Program | Angriparen kan | Men inte | Det som hindrar |
|---|---|---|---|
| viewer | Läsa den lånade filen, rita vad som helst i sitt eget fönster och då försöka lura användaren att välja fel fil | Ändra filen, behålla den efter återtagandet, nå andra filer, skicka något ut från datorn, få veta vad filerna heter | Kärnan och kopplingarna. Mot att bli lurad hjälper bara att fönstret är märkt (R9) och att picker visar vad som är utlånat (R18) |
| broker | Läsa allt i mappen, ge det till viewer och skicka fel namn till picker | Nå något utanför mappen, ändra i den, visa något, skicka något ut från datorn | Filsystemet innehåller bara mappen. Picker kontrollerar det den får |
| picker | Se alla visade namn, välja fil åt användaren och dölja vad som är utlånat | Läsa innehållet, skicka något ut från datorn | Inget hindrar ett falskt val. Därför ska picker vara liten |
| viewer_font, picker_font | Visa fel bokstäver i sitt eget program | Läsa filer. De har ingen koppling till något filsystem, utan *är* servern | Kopplingarna |
| inner | Allt som raderna ovan kan, tillsammans | Skriva i mappen, nå nätverk, hårdvara eller resten av disken | Den yttre init ger den bara raden i kartan. Dess konfiguration ligger i startavbilden och går inte att skriva i |

## Valen

1. **Kopian förseglas (`seal`), i stället för att förmedlaren får `RM`** (BR195). Kärnan ger då bara läsrätt till alla som får minnet, och det går inte att ångra. Det är ett enda anrop och ingen ny rättighet.
2. **En typsnittsserver per program.** Genodes dialogbibliotek hämtar typsnitt genom `File_system`. Visaren ska inte dela server med den betrodda filväljaren, eftersom den då kanske kan störa den (R13).
3. **Servern ser ett namn som vi har skrivit, aldrig ett som programmet valt.** Kopplingen skriver över det. Undantaget är vilken mapp programmet ber typsnittsservern om.
4. **Typsnitt räknas inte som användarens filer** (R2, BR196). Tjänsten heter `File_system`, men servern har bara typsnitt. Mappen i den räknas inte som en gräns, av samma skäl som i val 6. Skyddet är att inget annat än typsnitt finns där.
5. **C-biblioteket ska inte in i filväljaren** (BR197). Dialogbiblioteket ritar med `menu_view`, som avgör vilken rad musen pekar på och drar in C-biblioteket. Före P3.1 provas om filväljaren kan rita listan själv.
6. **Mappen är ett eget filsystem,** inte en mapp i ett större (BR198). Det ligger som en avbild i en fil. En mapp i ett större filsystem är ingen säker gräns, eftersom länkar leder ut ur den *(provat)*. I ett eget finns inget utanför.
7. **Visaren får lägst processortid** (BR199). Kärnan delar tiden per tråd, så ett program med många trådar tränger annars undan de andra *(provat)*.

8. **Visaren får bara en processor, den sista** (BR203). Skälet är ett fel i Genode som inte är utrett (#6034), där datorn kan frysa när ett program har trådar på flera. Den sista är aldrig samma som förmedlarens, utom på en dator med en enda. Platsen anges i en karta med 64 kolumner och två rader, som kärnan krymper till den verkliga. **Ändra inte platsen utan att fråga projektägaren:** låset är bara provat där.

## Genodes program runt `inner`

Samma form som tabellerna ovan, så att regelkontrollen kan visa att inget annat än `documents` når disken, och inget annat än `disk` når avbilden. `timer` får bara grunden, eftersom klockan i den här kärnan inte behöver någon hårdvara *(provat)*. *Alla* betyder att kopplingen inte begränsar vad programmet ber om. I testerna spelar programmet `desk` skärm, mus och tangentbord.

| Program | Tjänst | Namn | Från | Vad det ger | Varför | Steg |
|---|---|---|---|---|---|---|
| nitpicker | Timer | alla | timer | Klocka | Rita i jämn takt | P2 |
| disk | ROM | folder.raw | kärnan | Avbilden med mappen | Göra en disk av den | P2 |
| documents | Block | alla | disk | Läsa disken | Läsa filerna | P2 |
| documents | Timer | alla | timer | Klocka | Filservern | P2 |
| documents | RM | alla | kärnan | Egna minneskartor | Delen från NetBSD startar inte utan | P2 |

| Program | Filer |
|---|---|
| timer | `timer` |
| nitpicker | `nitpicker` |
| disk | `vfs_block`, `vfs.lib.so` |
| documents | `vfs`, `vfs.lib.so`, `vfs_rump.lib.so`, `rump.lib.so`, `rump_fs.lib.so` |

| Program | Minne | Kapabiliteter | Processor | Kärna | Övervakas | Underlag |
|---|---|---|---|---|---|---|
| timer | 4M | 120 | Vanlig | Alla | Nej | Provat |
| nitpicker | 12M | 300 | Vanlig | Alla | Nej | Provat |
| disk | 8M | 200 | Vanlig | Alla | Nej | Provat |
| documents | 32M | 300 | Vanlig | Alla | Nej | Provat |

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
