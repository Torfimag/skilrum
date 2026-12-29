# 0001 Byggsystem för tester på Genodes egen kärna
Datum: 2026-12-28 · Status: beslutat 2026-12-29 · Register: BR135

## Fråga
Vad bygger och startar våra program i lager 2: Goa eller Genodes eget byggsystem?

## Alternativ
1. **Genodes eget byggsystem och körverktyg.** Bygger mot samma gränssnitt som Goa och sätter ihop en avbild med Genodes egen kärna.
2. **Goa.** Enklare för den som skriver program, men kör bara på Linux och Sculpt. Där går återkallning inte att testa på Linux, och Sculpt är för stort för ett test som ska ta sekunder.
3. **Egna skript som anropar kompilatorn.** Minst att bära med sig, men då måste vi själva hålla reda på Genodes byggregler.

## Beslut och varför
Alternativ 1. Prövat: `./test 2` bygger fyra program och kör fem scenarier på Genodes egen kärna i QEMU på under en halv minut.

- Kärnan, `init` och timern är Genode Labs signerade filer för Sculpt 26.10.2. Bara våra egna program kompileras.
- Genodes verktyg sätter ihop avbilden. Python startar QEMU och dömer, så att domen inte ligger i samma verktyg som bygget.
- QEMU startar avbilden direkt med `bender`. GRUB behövs inte.
- Goa används senare för paketet till Sculpt.

## Följder, även de dåliga
- 2 MB av Genode ligger i repot, 1,6 MB av det som signerade arkiv.
- Genodes kompilator måste finnas, cirka 25 minuters bygge där den färdiga inte går att hämta.
- Byggsystemet är från 26.10.1, den senaste märkta versionen i Genodes källkod, och resten från 26.10.2.
- Startvägen skiljer sig från Sculpts, som startar med GRUB. Det är ett skäl till att lager 3 finns.

## När ska det omprövas?
När Goa kan köra direkt på Genodes egen kärna, eller när Genode-versionen byts.
