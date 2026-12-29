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
        "Łódź, Škoda & café.md",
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
        ("\u{C0}\u{17F}\u{180}\u{BF}", "\u{C0}\u{17F}\\u{180}\\u{BF}"),
        ("~\u{7E}", "~~"),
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

/// The longest name Genode allows, with the worst possible content, fits.
#[test]
fn r8_the_longest_name_fits() {
    assert_eq!(shown(&[0xFF; 127]).len(), 127 * 6);
    assert_eq!(logic::name::LONGEST_CODE, r"\u{10FFFF}".len());
}
