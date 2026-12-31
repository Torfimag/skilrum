# Logg

## Kö

*Högst tre i Nästa och högst en i Pågår.*

- **Pågår:** P2.2, visaren i ett fönster. Klar, väntar på att läsas och slås ihop
- **Nästa:** P2.3, en enkel förmedlare · F3, kontrollera datorn när den kommer. P0.1 med Goa och P0.2 väntar på den

## Pass

*En rad per arbetspass, senaste överst. Skriv vad som blev klart och var du slutade.*

| Datum | Klart | Nästa |
|---|---|---|
| 2026-12-30 | P2.2: visaren, `components/src/viewer`, visar en textfil i ett fönster på Genodes egen kärna. Textlogiken är i Rust (`text/`), för sig, så att den betrodda logiken är oförändrad byte för byte. Den klarar nej, en kopia som ljuger om sin längd, en fil på 1 MB och att filen tas tillbaka. R19 håller: inga tangenter. Men då når inte heller klick och hjul visaren, tvärtemot vad vi läst oss till, så man bläddrar genom att peka. Elva nya scenarier, där texten läses ur bilden av skärmen. Tolv inlagda fel: tio fångas, varav ett först när testet skärpts, och två gav ingen synlig skillnad. Första sidan i manualen | Läsa och slå ihop, sedan P2.3 |
| 2026-12-30 | P2.1, efter dina svar: mappen är ett eget filsystem, som en avbild i en fil (BR198), och gränserna i kontraktet gäller (BR199). Två förberedelser för undermappar och domänbyte står i kontraktet 1.1: varje rad har en sort, och varje lista har ett nummer som följer med svaret. Bara text är ändrad, inget är byggt | Läsa och slå ihop, sedan P2.2 |
| 2026-12-30 | P2.1, efter din läsning: R2 ändrad (BR196), försegling beslutad (BR195). Kartan 1.1 säger vad den omfattar. Nytt: `docs/kontrakt.md`, om filer, meddelanden, omstart, resurser och logg. Provat: visare som tar all processortid, avslutar sig och kraschar, och länkar på en ext2-disk. Rättat i kartan: en mapp i ett större filsystem är ingen säker gräns | Svara på BR198 och BR199, sedan P2.2 |
| 2026-12-30 | P2.1: rättighetskartan, `docs/rattighetskarta.md`. Formen är provad i QEMU med Genodes textprogram som visare, och Genodes rapport under drift stämmer med kartan. Utlånaren förseglar kopian (`seal`), så att visaren inte kan ändra den. Det kräver ingen ny rättighet, till skillnad från det tidigare förslaget med `RM`. Fyra nya scenarier, två av dem tvillingar, med en och två processorkärnor. Rättat i bedömningen: en otillåten skrivning (`WRITE violation`) kändes inte igen | Läsa kartan och svara på tre frågor, sedan P2.2 |
| 2026-12-29 | Efter dina två granskningar av `lender`, `panel` och `reader`: utlånaren kontrollerar att minnet räcker, säger till logiken när kopian misslyckas, har ett tak för antalet visare, och tar tillbaka filen och stannar vid en order som inte stämmer. Elva nya scenarier i `./test 2`, två av dem tvillingar. Nytt testprogram, `visitor`, som lånar fyra gånger i rad och behåller det den fått. Rättat i bedömningen: en läsning med mellanslag eller specialtecken missades. Alla inlagda fel röda. Provat: en utlånare som avslutar sig själv startas om, men inte läsaren. Därför slutar den svara i stället | Läsa och slå ihop, sedan P2.1 |
| 2026-12-29 | D7 beslutat (BR113): visaren visar vanlig text, med Genodes dialogbibliotek | P2.1 |
| 2026-12-29 | P1.3: D6 beslutat, C++-skal med Rust-logik för de betrodda komponenterna. Beslutspost 0002. P1 är klar | Beslut D7, sedan P2.1 |
| 2026-12-29 | P1.2: samma program som `test-logic` i Rust med std, byggt som Goa gör och kört på Genodes kärna i QEMU. Samma 33 rader som C++-varianten, men std drar in C-biblioteket (libc/vfs/libm/posix ≈3 MB), kräver ≈3× RAM och ≈1,6× kapabiliteter, är bara x86-64 och når inte Genodes sessioner. Underlag till BR112 i `skilrum-plan` PR 4 (ovanpå PR 3). Ingen ändring i rättighetskärnan; bara den här loggraden i `skilrum` | Läsa och slå ihop PR 3, sedan P1.3 (beslut D6) |
| 2026-12-29 | P1.1 sammanslagen. Omstartsprovet är ett fast test i `./test 2`: utlånaren hänger sig eller kraschar, och en inre `init` startar om den på cirka 0,4 sekunder. Därefter läser ingen, och inget från den första når den andra. Med tvilling | Läsa och slå ihop, sedan P1.2 |
| 2026-12-29 | P1.1 efter din tredje fråga: vad `Copy` kräver av skalet är nedskrivet, och R6 säger att bara förmedlaren når mappen (2.3). Provat i kopior: en öppen fil i Genode följer namnet och inte filen. `init` startar om en utlånare som hängt sig eller kraschat på 0,7–0,8 sekunder, och inget från den gamla når den nya | Läsa och slå ihop, sedan omstartsprovet som fast test och P1.2 |
| 2026-12-29 | P1.1 efter din andra granskning: filväljaren måste kvittera att den är stängd, logiken beställer kopian, och numren får aldrig lämna förmedlaren. `show` svarar helt, avkortat eller inget, och R8 säger att ett avkortat namn inte går att välja (2.2). Nya fasta tester: två processorkärnor, och Genodes eget typsnitt | Läsa och slå ihop, sedan P1.2 |
| 2026-12-29 | P1.1 efter granskning av `loan.rs` och `name.rs`: logiken skiljer visarna åt, alla svar bär nummer, frigjort minne kvitteras och tidsgränsen ligger i logiken. Kortare teckenlista, eftersom Genodes typsnitt saknar 108 av de tecken som visades. Nytt fynd: en läsare kan läsa vidare om utlånaren kraschar, eget test i P3.4 | Läsa och slå ihop, sedan P1.2 |
| 2026-12-29 | P1.1: Rust utan standardbibliotek anropas från C++ på Genodes kärna. Logiken avgör när en fil lånas ut och tas tillbaka, och hur filnamn visas. `./test deep` med mutationer och fuzzning. BR135 och BR190 införda. Byggsystemet uppdaterat till 26.10.1 | Läsa och slå ihop, sedan P1.2 |
| 2026-12-28 | P0.3 och P0.4: egna program på Genodes egen kärna (Sculpt 26.10.2) i QEMU, bedömda av `./test 2`. *Genode-prov* omkört på 26.10. Nytt fynd: ett program som får öppna egna loggsessioner kan förfalska andras loggrader | Läsa och slå ihop, bestämma byggsystem (BR135), sedan P1.1 |
| 2026-12-27 | Arbetssättet bestämt. Reglerna i version 2.0. Startfilerna klara | Skapa repona |
| 2026-12-25 | Reglerna godkända (F4). Startfiler till repot framtagna (F2) | Skapa repot, slå på inställningarna, köp dator (F3) |
