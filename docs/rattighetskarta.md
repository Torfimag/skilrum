# Rättighetskarta

*Version 1.3 · Senast ändrad 2026-12-30 · Gäller när projektägaren har godkänt den. Hör till reglerna R1 och R17. En ändring som ger någon mer rätt kräver ett skäl i samma pull request. Regelkontrollen (P2.4) ska läsa tabellerna, så behåll deras form.*

**Kartan svarar på en fråga: vad kan varje program nå?** Det som inte står här finns inte. Namnen är de som används i konfigurationen.

| Fråga | Svaret står i |
|---|---|
| Vad kan programmet nå? | Den här kartan |
| Hur får det använda det: filer, meddelanden, omstart, gränser? | `kontrakt.md` |
| Vad lovar vi, och hur testas det? | `regler.md` |
| Sidokanaler, det som syns på skärmen, fel i kärnan och drivrutinerna | Ingår inte. Se *Det här omfattas inte*, sist |

```
yttre init (Genode)
├─ kärnan, timer, nitpicker, drivrutiner, filserver     Genodes delar, se sist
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
| broker | File_system | documents | filserver | Läsa i ett filsystem som bara är mappen | Kopiera filen | P2 |
| broker | Timer | broker | timer | Klocka | Ta tillbaka i tid | P2 |
| picker | Picker | picker | broker | Visade namn, svara, ta tillbaka | Användarens val | P3 |
| picker | Gui | picker | nitpicker | Eget fönster överst och mus | Får inte täckas | P3 |
| picker | File_system | font | picker_font | Läsa typsnitt | Dialogbiblioteket | P3 |
| picker | Timer | picker | timer | Klocka | Hindra förhastade klick | P3 |
| picker | PD, CPU, LOG | view | kärnan | Ett hjälpprogram, `menu_view` | Dialogbiblioteket | P3 |
| inner | ROM, PD, CPU, LOG, Timer, Gui, File_system | bara namnen ovan | yttre init | Det som raderna ovan kräver | Dela ut, starta om | P2 |

- **viewer** kan aldrig ändra kopian, och förlorar den när den tas tillbaka.
- **broker** kan aldrig skriva i mappen. Den erbjuder `ROM` till viewer och `Picker` till picker.
- **picker** ser aldrig innehåll eller originalnamn.
- **viewer_font** och **picker_font** får bara grunden och två typsnittsfiler, och erbjuder dem till var sitt program. De får aldrig innehålla något annat, se val 4.
- **picker** behöver klick, till skillnad från viewer. Skärmservern släpper då även fram tangenter så länge musknappen hålls nere *(provat)*. Löses i P3.1.
- **viewer** och **picker** har ingen koppling till varandra. En begäran från viewer öppnar pickers fönster, men bara genom broker.
- *Raderna för typsnitt och `view` i picker utgår om den kan rita utan dialogbiblioteket (BR197).*

## Gränser

| Program | Minne | Kapabiliteter | Processor | Underlag |
|---|---|---|---|---|
| viewer | 12M | 400 | Lägst | Provat med 1 MB. 8M räcker nätt och jämnt, 7M inte. Kapabiliteter: 220 räcker |
| viewer_font | 4M | 150 | Lägst | Provat |
| broker | 6M | 150 | Vanlig | Provat med 4 kB. Sätts om i P2.3 |
| picker | 12M | 400 | Vanlig | Uppskattat efter viewer. Sätts om i P3.1 |
| picker_font | 4M | 150 | Vanlig | Som viewer_font |
| inner | 64M | 2000 | Vanlig | Uppskattat. Utan filväljaren räcker 40M och 1200 |

Minne och kapabiliteter är tak. **Processorn har inget tak,** bara en ordning: ett program med *Lägst* får minst när andra behöver den. Se `kontrakt.md`.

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

## Genodes delar som vi måste lita på

| Del | Når |
|---|---|
| Kärnan och yttre init | Allt |
| nitpicker | Alla fönster, all inmatning |
| Drivrutiner för skärm, mus och tangentbord | Sin hårdvara |
| Filservern | Filsystemet med mappen. Den håller förmedlaren till läsning |
| `vfs_block`, som gör avbilden till en disk, och filservern under den | Avbilden med mappen. Förmedlaren når ingen av dem |
| timer | Klockan |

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
