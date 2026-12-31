//! What the viewer shows of a file.
//!
//! The viewer is not trusted, so nothing here protects anyone but the viewer itself
//! and its user. A file may hold anything at all.

use text::{COLUMNS, MAX_FILE, ROOM, Row, down, open, up};

/// Every character that the viewer shows as it is, besides printable ASCII and the
/// spaces. `tools/font.py` reads this line and checks that Genode's font has them.
const SIGNS: &str = "¡¢£¤¥¦§¨©ª«¬®¯°±²³´µ¶·¸¹º»¼½¾¿ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖ×ØÙÚÛÜÝÞßàáâãäåæçèéêëìíîïðñòóôõö÷øùúûüýþÿ–—‘’“”„•…€";

fn copy(version: u32, length: u32, content: &[u8]) -> Vec<u8> {
    let mut copy = version.to_le_bytes().to_vec();
    copy.extend(length.to_le_bytes());
    copy.extend(content);
    copy
}

/// All rows, and where each one starts.
fn rows(file: &[u8]) -> Vec<(usize, String)> {
    let mut rows = Vec::new();
    let mut start = 0;
    while start < file.len() {
        let row = Row::read(file, start);
        assert!(
            row.next > start && row.next <= file.len(),
            "stuck at {start}"
        );
        let text = String::from_utf8(row.text().to_vec()).expect("a row is always text");
        assert!(text.chars().count() <= COLUMNS && row.text().len() <= ROOM);
        rows.push((start, text));
        start = row.next;
    }
    rows
}

fn shown(file: &[u8]) -> Vec<String> {
    rows(file).into_iter().map(|(_, text)| text).collect()
}

// --- The copy from the broker ------------------------------------------------

#[test]
fn a_copy_holds_a_version_a_length_and_the_file() {
    assert_eq!(open(&copy(1, 3, b"abc")), Some(&b"abc"[..]));
    // Memory comes in whole pages, so there is more after the file.
    assert_eq!(open(&copy(1, 3, b"abc\0\0\0")), Some(&b"abc"[..]));
    assert_eq!(open(&copy(1, 0, b"")), Some(&b""[..]));
}

#[test]
fn a_length_that_is_not_true_is_never_believed() {
    assert_eq!(open(&copy(1, 4, b"abc")), None);
    assert_eq!(open(&copy(1, u32::MAX, b"abc")), None);
    for short in 0..8 {
        assert_eq!(open(&copy(1, 0, b"")[..short]), None);
    }
}

#[test]
fn another_version_is_not_read() {
    for version in [0, 2, 0x0100_0000, u32::MAX] {
        assert_eq!(open(&copy(version, 3, b"abc")), None);
    }
}

#[test]
fn a_file_may_have_one_megabyte_and_no_more() {
    assert_eq!(MAX_FILE, 1_048_576);
    let content = vec![b'a'; MAX_FILE + 1];
    let length = |bytes: usize| open(&copy(1, bytes as u32, &content)).map(<[u8]>::len);
    assert_eq!(length(MAX_FILE), Some(MAX_FILE));
    assert_eq!(length(MAX_FILE + 1), None);
}

// --- Rows ----------------------------------------------------------------------

#[test]
fn lines_become_rows() {
    assert_eq!(shown(b"one\ntwo"), ["one", "two"]);
    assert_eq!(shown(b"one\ntwo\n"), ["one", "two"]);
    assert_eq!(shown(b"one\r\ntwo\r\n"), ["one", "two"]);
    assert_eq!(shown(b"\n\n  a b \n"), ["", "", "  a b "]);
    assert!(shown(b"").is_empty());
}

#[test]
fn a_long_line_goes_on_in_the_next_row() {
    let line = "0123456789".repeat(17);
    let expected = [&line[..80], &line[80..160], &line[160..]];
    assert_eq!(shown(line.as_bytes()), expected);
    // A line that is just full does not leave an empty row behind it.
    for end in ["\n", "\r\n"] {
        let file = format!("{}{end}x", &line[..80]);
        assert_eq!(shown(file.as_bytes()), [&line[..80], "x"]);
    }
}

/// Genode's label silently throws away what it has no room for, so a row may be short.
#[test]
fn a_row_never_has_more_bytes_than_the_label_takes() {
    assert_eq!(ROOM, 192);
    let euros = |count| "€".repeat(count);
    assert_eq!(shown(euros(65).as_bytes()), [euros(64), "€".into()]);
    // One byte is left before the last `€`, which is not enough.
    let file = euros(63) + "ab€åbc";
    assert_eq!(shown(file.as_bytes()), [euros(63) + "ab", "€åbc".into()]);
    // Two bytes each is no trouble.
    assert_eq!(shown("å".repeat(80).as_bytes()), ["å".repeat(80)]);
}

#[test]
fn ordinary_signs_are_shown_as_they_are() {
    let ascii: String = (' '..='~').collect();
    assert_eq!(shown(ascii.as_bytes()).concat(), ascii);
    assert_eq!(shown(SIGNS.as_bytes()).concat(), SIGNS);
    assert_eq!(shown("10\u{A0}000 kr".as_bytes()), ["10 000 kr"]);
}

#[test]
fn everything_else_becomes_codes() {
    for (file, expected) in [
        (&b"a\xFFb"[..], r"a\x{FF}b"),
        (b"\xE2\x82", r"\x{E2}\x{82}"), // the beginning of a character
        (b"\xE2\x82a", r"\x{E2}\x{82}a"),
        (b"\xF0\x9F\x98", r"\x{F0}\x{9F}\x{98}"),
        (b"\xC0\x80", r"\x{C0}\x{80}"), // a zero in disguise
        (b"a\0b", r"a\u{0}b"),
        (b"\x1B[31m", r"\u{1B}[31m"),
        (b"a\rb", r"a\u{D}b"), // not the end of a line by itself
        (b"\r", r"\u{D}"),
        (b"\r\r\n", r"\u{D}"),
        (b"\x7F", r"\u{7F}"),
        ("\u{80}\u{9F}".as_bytes(), r"\u{80}\u{9F}"),
        ("\u{AD}".as_bytes(), r"\u{AD}"),
        ("\u{202E}abc".as_bytes(), r"\u{202E}abc"),
        ("a\u{308}".as_bytes(), r"a\u{308}"),
        ("Łódź".as_bytes(), r"\u{141}ód\u{17A}"),
        ("😀\u{10FFFF}".as_bytes(), r"\u{1F600}\u{10FFFF}"),
    ] {
        assert_eq!(shown(file), [expected], "{file:?}");
    }
}

#[test]
fn every_character_is_plain_or_a_code() {
    for c in '\0'..=char::MAX {
        if matches!(c, '\n' | '\t' | '\u{A0}') {
            continue;
        }
        let plain = matches!(c, ' '..='~') || SIGNS.contains(c);
        let expected = if plain {
            c.to_string()
        } else {
            format!("\\u{{{:X}}}", c as u32)
        };
        assert_eq!(shown(c.to_string().as_bytes()), [expected]);
    }
}

#[test]
fn a_code_is_never_broken_in_two() {
    // It is six signs long, so from the 75th column there is no room.
    for before in 70..=80 {
        let mut file = vec![b'a'; before];
        file.extend(b"\xFFb");
        let text = "a".repeat(before);
        if before + 6 < 80 {
            assert_eq!(shown(&file), [text + r"\x{FF}b"]);
        } else if before + 6 == 80 {
            assert_eq!(shown(&file), [text + r"\x{FF}", "b".into()]);
        } else {
            assert_eq!(shown(&file), [text, r"\x{FF}b".into()]);
        }
    }
}

#[test]
fn a_tab_goes_to_the_next_eighth_column() {
    assert_eq!(shown(b"\ta\tbc\td"), ["        a       bc      d"]);
    assert_eq!(shown(b"1234567\tx"), ["1234567 x"]);
    assert_eq!(shown(b"12345678\tx"), ["12345678        x"]);
    let file = ["a".repeat(80), "\tb".into()].concat();
    assert_eq!(
        shown(file.as_bytes()),
        ["a".repeat(80), " ".repeat(8) + "b"]
    );
}

#[test]
fn nothing_is_read_outside_the_file() {
    for start in [3, 4, usize::MAX] {
        let row = Row::read(b"abc", start);
        assert_eq!((row.next, row.text()), (start, &b""[..]));
    }
}

// --- Moving about --------------------------------------------------------------

/// Files with everything that can go wrong at the edge of a row.
fn awkward() -> Vec<Vec<u8>> {
    let long = [&b"\xFF\xE2\x82\t\xC3\xA5"[..], &[b'x'; 77]].concat();
    vec![
        vec![],
        b"\n".to_vec(),
        b"one\n\n\r\nfour\r\n\r".to_vec(),
        long.repeat(9),
        [
            &long.repeat(3)[..],
            b"\n\n",
            &long.repeat(2),
            b"\r\n",
            &[b'y'; 160],
            b"\nz",
        ]
        .concat(),
        (0..=255).collect(),
        [&[b'a'; 80][..], b"\n", &[b'b'; 80], b"\r\n", &[b'c'; 80]].concat(),
    ]
}

#[test]
fn up_and_down_go_the_right_number_of_rows() {
    for file in awkward() {
        let mut starts: Vec<_> = rows(&file).into_iter().map(|(start, _)| start).collect();
        starts.push(file.len());
        let last = starts.len() - 1;
        for (i, &start) in starts.iter().enumerate() {
            for by in (0..=last + 2).chain([usize::MAX]) {
                let above = starts[i.saturating_sub(by)];
                assert_eq!(up(&file, start, by), above, "{by} up from {start}");
                let below = starts[i.saturating_add(by).min(last)];
                assert_eq!(down(&file, start, by), below, "{by} down from {start}");
            }
        }
    }
}

#[test]
fn a_place_that_is_not_the_start_of_a_row_does_no_harm() {
    for file in awkward() {
        for start in (0..file.len() + 3).chain([usize::MAX]) {
            for by in [0, 1, 2, 50] {
                assert!(up(&file, start, by) <= file.len());
                assert!(down(&file, start, by) <= file.len());
            }
            let above = up(&file, start, 1);
            assert!(rows(&file).iter().any(|(s, _)| *s == above) || file.is_empty());
        }
    }
}

#[test]
fn a_whole_megabyte_can_be_read_from_the_end_to_the_start() {
    for (line, count) in [("\n", MAX_FILE), ("\u{FF}", MAX_FILE / 2 / 80 + 1)] {
        let file = line.repeat(MAX_FILE / line.len()).into_bytes();
        assert_eq!(file.len(), MAX_FILE);
        assert_eq!(rows(&file).len(), count);
        assert_eq!(up(&file, MAX_FILE, count - 1), rows(&file)[1].0);
        assert_eq!(up(&file, MAX_FILE, count), 0);
        assert_eq!(down(&file, 0, count), MAX_FILE);
    }
}
