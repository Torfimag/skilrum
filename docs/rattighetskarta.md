# Rättighetskarta

*Version 1.0 · Senast ändrad 2026-12-30 · Gäller när projektägaren har godkänt den. Hör till reglerna R1 och R17. En ändring som ger någon mer rätt kräver ett skäl i samma pull request. Regelkontrollen (P2.4) ska läsa tabellerna, så behåll deras form.*

**Det som inte står här finns inte.** Namnen är de som används i konfigurationen.

```
yttre init (Genode)
├─ kärnan, timer, nitpicker, drivrutiner, filserver     Genodes delar, se sist
└─ inner            en egen init. Startar om broker om den slutar svara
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
| viewer | Gui | viewer | nitpicker | Eget fönster och mus | Visa och bläddra | P2 |
| viewer | File_system | font | viewer_font | Läsa typsnitt | Dialogbiblioteket | P2 |
| viewer | Timer | viewer | timer | Klocka | Dialogbiblioteket | P2 |
| viewer | PD, CPU, LOG | view | kärnan | Ett hjälpprogram, `menu_view` | Dialogbiblioteket | P2 |
| broker | File_system | documents | filserver | Läsa i en enda mapp | Kopiera filen | P2 |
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
- **viewer_font** och **picker_font** får bara grunden och två typsnittsfiler, och erbjuder dem till var sitt program.

## Gränser

| Program | Minne | Kapabiliteter | Underlag |
|---|---|---|---|
| viewer | 12M | 400 | Provat med en rad text. Sätts om i P2.2 med 1 MB |
| viewer_font | 4M | 150 | Provat |
| broker | 6M | 150 | Provat med 4 kB. Sätts om i P2.3 |
| picker | 12M | 400 | Uppskattat efter viewer. Sätts om i P3.1 |
| picker_font | 4M | 150 | Som viewer_font |
| inner | 64M | 2000 | Uppskattat. Utan filväljaren räcker 40M och 1200 |

## Vad ingen av dem får

Tangentbord, nätverk, urklipp, skärmbild, andras loggar, avlyssning (`TRACE`), hårdvara (`IO_MEM`, `IO_PORT`, `IRQ`), egna minneskartor (`RM`) eller att ändra konfigurationen. `inner` har dem inte heller och kan därför inte dela ut dem.

---

# Bakgrund till kartan

## Om ett program tas över

| Program | Angriparen kan | Men inte |
|---|---|---|
| viewer | Läsa den lånade filen, rita vad som helst i sitt eget fönster, använda processortid | Ändra filen, nå andra filer, skicka något ut från datorn |
| broker | Läsa allt i mappen och ge det till visaren | Ändra något i mappen, visa något, skicka något ut från datorn |
| picker | Se alla visade namn och välja fel fil åt användaren | Läsa innehållet, skicka något ut från datorn |

## Valen

1. **Kopian förseglas (`seal`), i stället för att förmedlaren får `RM`** (BR195). Kärnan ger då bara läsrätt till alla som får minnet, och det går inte att ångra. Det är ett enda anrop och ingen ny rättighet.
2. **En typsnittsserver per program.** Genodes dialogbibliotek hämtar typsnitt genom `File_system`. Visaren ska inte dela server med den betrodda filväljaren, eftersom den då kanske kan störa den (R13).
3. **Servern ser ett namn som vi har skrivit, aldrig ett som programmet valt.** Kopplingen skriver över det. Undantaget är vilken mapp programmet ber typsnittsservern om.
4. **Typsnitten bryter mot ordalydelsen i R2,** "aldrig en koppling till filsystemet". Servern har bara typsnitt, men tjänsten heter `File_system`. *Öppen fråga, BR196.*
5. **`menu_view` blir betrodd kod i filväljaren.** Den ritar namnen och avgör vilken rad musen pekar på, och drar in C-biblioteket. *Avgörs före P3.1, BR197.*

## Genodes delar som vi måste lita på

| Del | Når |
|---|---|
| Kärnan och yttre init | Allt |
| nitpicker | Alla fönster, all inmatning |
| Drivrutiner för skärm, mus och tangentbord | Sin hårdvara |
| Filservern | Hela sin disk. Den håller förmedlaren till en mapp och till läsning |
| timer | Klockan |

## Provat 2026-12-30, i QEMU på Genodes egen kärna

- **Formen,** med `inner`, `viewer_font`, testprogrammet `lender` som förmedlare och Genodes eget textprogram som visare. Filen visades. Genodes egen rapport under drift visade inga andra kopplingar än kartans och testprogrammets egna.
- **Varje rad för visaren behövs.** Utan någon av dem visades ingenting. *Provat utan `inner`.*
- **Inga tangenter:** med `focus: none` nådde ingen tangent visaren, med `focus: click` gjorde de det. *Provat utan `inner`.*
- **Förseglingen** är ett fast test i `./test 2`, med en och två processorkärnor.

**Inte provat:** filväljarens rader, mappen, att typsnittsservern nekar skrivning, Sculpt och riktig dator.
