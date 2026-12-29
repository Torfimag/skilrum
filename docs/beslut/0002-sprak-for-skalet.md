# 0002 Språk för de betrodda komponenternas skal
Datum: 2026-12-29 · Status: beslutat 2026-12-29 · Register: BR112 (D6)

## Fråga
Vilket språk skriver vi den del i som pratar med Genode? Reglerna, som avgör vem som får vad, är redan skrivna i Rust.

## Alternativ
1. **C++-skal med logik i Rust.** Skalet anropar Genode och lyder logiken. Logiken har inget standardbibliotek.
2. **Allt i Rust, med ett tunt eget lager mot Genode.** Ingen har gjort det färdigt, och det kostar cirka 8 pass extra.
3. **Rust med standardbiblioteket, genom Genodes C-bibliotek.** Det stöd som finns i Genode i dag.

## Beslut och varför
Alternativ 1, för alla betrodda komponenter. Alternativ 1 och 3 är provade med samma program på Genodes egen kärna i QEMU (P1.1 och P1.2). Alternativ 2 är inte provat.

| | 1. C++ och Rust | 3. Rust med standardbiblioteket |
|---|---|---|
| Når Genodes sessioner och signaler | Ja | Nej |
| Extra bibliotek i den betrodda koden | Inga | Cirka 3 MB, bland annat hela C-biblioteket |
| Minne | Cirka 0,55 MB | Cirka 1,7 MB |
| Kompilator | Vanlig Rust | Kräver funktioner som inte finns i vanlig Rust |

Den första raden avgör. Förmedlaren och filväljaren delar ut rättigheter genom Genodes sessioner, och dit når inte alternativ 3.

## Följder, även de dåliga
- C++ finns kvar i det betrodda skalet, och där hjälper inte Rust mot minnesfel. Skalet ska därför vara litet och inte fatta egna beslut.
- Gränsen mellan C++ och Rust måste testas för sig. Det gör `./test deep` och `./test 2`.
- Alternativ 3 är möjligt för vanliga portade program, som inte är betrodda.

## När ska det omprövas?
När Genode får ett eget stöd för Rust som når sessionerna, eller efter konceptbeviset om vi väljer att bygga det tunna lagret. Logiken är densamma i båda fallen, så bara skalet byts.
