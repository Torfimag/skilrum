//! File names must be shown without misleading the user (R8).

use logic::name::show;

fn shown(name: &[u8]) -> String {
    let mut out = [0; 2048];
    let length = show(name, &mut out);
    String::from_utf8(out[..length].to_vec()).expect("not text")
}

#[test]
fn r8_ordinary_names_are_unchanged() {
    for name in [
        "rapport.pdf",
        "Årsbudget 2027 (utkast).txt",
        "Þórður og Æsa ð.txt",
        "Ærø, Göteborg & café.md",
        "a",
    ] {
        assert_eq!(shown(name.as_bytes()), name);
    }
}

#[test]
fn r8_known_tricks_become_visible() {
    for (name, expected) in [
        // Right-to-left override: looks like "fakturaexe.pdf"
        ("faktura\u{202E}fdp.exe", r"faktura\u{202E}fdp.exe"),
        ("a\u{200B}b", r"a\u{200B}b"),       // zero width space
        ("a\u{AD}b", r"a\u{AD}b"),           // soft hyphen
        ("a\u{A0}b", r"a\u{A0}b"),           // no-break space
        ("a\u{FEFF}b", r"a\u{FEFF}b"),       // byte order mark
        ("a\u{30A}", r"a\u{30A}"),           // combining ring
        ("rad1\nrad2", r"rad1\u{A}rad2"),    // line feed
        ("a\tb\r", r"a\u{9}b\u{D}"),         // tab and carriage return
        ("a\u{1B}[31m", r"a\u{1B}[31m"),     // terminal colour
        ("a\u{7F}\u{80}", r"a\u{7F}\u{80}"), // DEL and a C1 control
        ("рeport", r"\u{440}eport"),         // Cyrillic letter that looks like p
        ("a…", r"a\u{2026}"),                // our own mark for a cut name
        ("😀", r"\u{1F600}"),
        ("\u{10FFFF}", r"\u{10FFFF}"),
        ("\0", r"\u{0}"),
        ("Łódź", r"\u{141}ód\u{17A}"), // the font has no ź, see `is_plain`
        ("Đ", r"\u{110}"),             // looks exactly like the Icelandic Ð
        ("2×4", r"2\u{D7}4"),          // looks like x
    ] {
        assert_eq!(shown(name.as_bytes()), expected, "{name:?}");
    }
}

#[test]
fn r8_a_name_cannot_imitate_a_code() {
    assert_eq!(shown(br"a\u{202E}"), r"a\u{5C}u{202E}");
}

#[test]
fn r8_spaces_that_cannot_be_seen_become_codes() {
    assert_eq!(shown(b"a b"), "a b");
    assert_eq!(shown(b" a"), r"\u{20}a");
    assert_eq!(shown(b"a "), r"a\u{20}");
    assert_eq!(shown(b"a   b"), r"a \u{20}\u{20}b");
    assert_eq!(shown(b" "), r"\u{20}");
}

#[test]
fn r8_bytes_that_are_not_text_become_codes() {
    assert_eq!(shown(b"a\xFFb"), r"a\x{FF}b");
    assert_eq!(shown(b"\xC3"), r"\x{C3}"); // half a letter
    assert_eq!(shown(b"a\xE2\x80"), r"a\x{E2}\x{80}");
    assert_eq!(shown(b"\xED\xA0\x80"), r"\x{ED}\x{A0}\x{80}"); // surrogate
    assert_eq!(shown(b"a \xFF"), r"a \x{FF}");
}

#[test]
fn r8_a_cut_name_is_marked() {
    let cut = |name: &[u8], size: usize| {
        let mut out = vec![0; size];
        let length = show(name, &mut out);
        String::from_utf8(out[..length].to_vec()).expect("not text")
    };
    assert_eq!(cut(b"abcdef", 6), "abcdef");
    assert_eq!(cut(b"abcdefg", 6), "abc…");
    assert_eq!(cut(b"abcd", 4), "abcd");
    assert_eq!(cut(b"abcde", 4), "a…");
    assert_eq!(cut("åäö".as_bytes(), 6), "åäö");
    assert_eq!(cut("åäöå".as_bytes(), 6), "å…"); // never half a letter
    assert_eq!(cut(b"ab\nc", 7), "ab…"); // never half a code
    assert_eq!(cut(b"abcd", 3), "…");
    // Too little room even for the mark: nothing is shown, and nothing written.
    assert_eq!(cut(b"abcd", 2), "");
    assert_eq!(cut(b"a", 0), "");
    assert_eq!(cut(b"", 10), "");
}

/// Every sign that may be shown as it is, apart from ASCII. Written out so that a
/// human can see what they look like.
const LETTERS: &str = "ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖØÙÚÛÜÝÞßàáâãäåæçèéêëìíîïðñòóôõöøùúûüýþÿ";

#[test]
fn r8_every_character_there_is() {
    let mut out = [0; 32];
    let mut plain = 0;
    for c in '\0'..=char::MAX {
        let name = format!("x{c}x");
        let listed = matches!(c, ' '..='~') && c != '\\' || LETTERS.contains(c);
        let expected = if listed {
            plain += 1;
            name.clone()
        } else {
            format!("x\\u{{{:X}}}x", u32::from(c))
        };
        let length = show(name.as_bytes(), &mut out);
        assert_eq!(&out[..length], expected.as_bytes(), "{c:?}");
    }
    assert_eq!(plain, 94 + 62);
}

/// Turns what is shown back into the name.
fn read_back(shown: &str) -> Vec<u8> {
    let mut name = Vec::new();
    let mut rest = shown;
    while let Some(c) = rest.chars().next() {
        let length = if c == '\\' {
            let end = rest.find('}').expect("half a code");
            let number = u32::from_str_radix(&rest[3..end], 16).unwrap();
            match &rest[..3] {
                r"\u{" => {
                    let c = char::from_u32(number).unwrap();
                    name.extend(c.encode_utf8(&mut [0; 4]).as_bytes());
                }
                // Lower than 0x80 is always text, and must not be shown as this.
                r"\x{" if number >= 0x80 => name.push(number.try_into().unwrap()),
                other => panic!("{other}"),
            }
            end + 1
        } else {
            name.extend(&rest.as_bytes()[..c.len_utf8()]);
            c.len_utf8()
        };
        rest = &rest[length..];
    }
    name
}

/// Every sequence of up to three bytes, valid or not, and longer ones that are
/// close to where the rules for UTF-8 change. Nothing is lost.
#[test]
fn r8_every_short_sequence_of_bytes() {
    // First and last byte of each kind: control sign, ASCII, the middle of a
    // letter, and the start of a letter of two, three or four bytes.
    const EDGES: [u8; 18] = [
        0x00, 0x20, 0x41, 0x7F, 0x80, 0x8F, 0x90, 0x9F, 0xA0, 0xBF, 0xC0, 0xC2, 0xE0, 0xED, 0xF0,
        0xF4, 0xF5, 0xFF,
    ];
    // All 17 million take a second in a release build but 15 without optimisation.
    // The tests are run both ways, so nothing is left out.
    let every: Vec<u8> = (0..=0xFF).collect();
    let third = if cfg!(debug_assertions) {
        &EDGES[..]
    } else {
        &every[..]
    };

    let mut out = [0; 64];
    let mut check = |name: &[u8]| {
        let length = show(name, &mut out);
        let shown = std::str::from_utf8(&out[..length]).expect("not text");
        assert_eq!(read_back(shown), name, "{shown}");
    };
    for a in 0..=0xFF {
        check(&[a]);
        for b in 0..=0xFF {
            check(&[a, b]);
            for c in third {
                check(&[a, b, *c]);
            }
        }
    }
    for a in 0xC0..=0xFF {
        for b in EDGES {
            for c in EDGES {
                for d in EDGES {
                    check(&[a, b, c, d]);
                    check(&[a, b, c, d, 0x20]);
                    check(&[a, b, c, d, 0x80]);
                }
            }
        }
    }
}

/// Every size of the buffer, from nothing to more than enough.
#[test]
fn r8_every_size_of_the_buffer() {
    const UNTOUCHED: u8 = 0xEE;
    for name in [
        "abcdef".as_bytes(),
        "åäöÅÄÖ".as_bytes(),
        "a\u{202E}b\u{10FFFF}\u{7}c".as_bytes(),
        "ab…c".as_bytes(),
        b" a  b ",
        b"\xFF\xC3a\xE2\x80",
        &[0xFF; 127],
        &[b'a'; 127],
    ] {
        let full = shown(name);
        // Where the text may be cut: between whole signs and whole codes.
        let mut ends = vec![0];
        while let Some(rest) = full.get(ends[ends.len() - 1]..).filter(|r| !r.is_empty()) {
            let length = match rest.strip_prefix('\\') {
                Some(_) => rest.find('}').unwrap() + 1,
                None => rest.chars().next().unwrap().len_utf8(),
            };
            ends.push(ends[ends.len() - 1] + length);
        }
        for size in 0..=full.len() + 2 {
            let expected = if size >= full.len() {
                full.clone()
            } else {
                // As much as there is room for, together with the mark.
                let end = ends.iter().rev().find(|end| **end + "…".len() <= size);
                end.map_or(String::new(), |end| format!("{}…", &full[..*end]))
            };
            let mut out = vec![UNTOUCHED; size + 8];
            let length = show(name, &mut out[..size]);
            assert_eq!(&out[..length], expected.as_bytes(), "{name:?}, {size}");
            assert!(out[size..].iter().all(|byte| *byte == UNTOUCHED));
        }
    }
}

/// The longest name Genode allows, with the worst possible content, fits.
#[test]
fn r8_the_longest_name_fits() {
    assert_eq!(shown(&[0xFF; 127]).len(), 127 * 6);
    assert_eq!(logic::name::LONGEST_CODE, r"\u{10FFFF}".len());
}
