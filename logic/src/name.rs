//! Shows a file name without misleading the user (rule R8).
//!
//! A character is shown as it is only if it is on a short list, see [`is_plain`].
//! Everything else becomes a code: `\u{202E}` for a character, `\x{FF}` for a byte
//! that is not text. The backslash itself is a code too, so a name cannot imitate
//! one, and two different names never give the same text unless they are cut.
//!
//! # What the caller must do
//!
//! This module decides how a name may be shown. That helps only if nobody shows it
//! in any other way.
//!
//! - **Never show the original name.** The file broker keeps it to itself. The
//!   picker gets the text from here and the number of the row, and answers with
//!   the number. It then has no original name to show by mistake.
//! - **[`Shown::Whole`] is the only name a user may choose a file by.** Give `out`
//!   [`ROOM_PER_BYTE`] times the length of the name and it always fits. The picker
//!   must break a long text into several lines, and never hide a part of it.
//! - **[`Shown::Cut`] does not say which file it is.** Two files can give the same
//!   text, and the end of the name, such as `.exe`, is not seen. The mark is no
//!   protection by itself, because `…` and three full stops look much the same.
//! - **[`Shown::Nothing`] means that there is no name to show.** The file must not
//!   be in the list. Say how many were left out, so that they do not vanish in
//!   silence.
//!
//! The text can still be hard to read right. `0` and `O`, or `1`, `l` and `I`, are
//! told apart only by a font that draws them differently, so the choice of font
//! is a part of the protection.

/// What is now in `out`, with the length in bytes.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Shown {
    /// The whole name.
    Whole(usize),
    /// The beginning of the name, and `…`.
    Cut(usize),
    /// Nothing. The name is empty, or there is not even room for `…`.
    Nothing,
}

/// An `out` this many times as long as the name has room for all of it. The worst
/// is a byte that is not text: one byte becomes the six in `\x{FF}`.
pub const ROOM_PER_BYTE: usize = 6;

/// Ends a name that did not fit. It is not on the list of characters shown as
/// they are, so a name that contains it cannot pass for a cut one.
const CUT: &[u8] = "…".as_bytes();

/// The length of the longest code, `\u{10FFFF}`.
pub const LONGEST_CODE: usize = 10;

/// Writes the name to `out` as text. See above for what the caller must do.
pub fn show(name: &[u8], out: &mut [u8]) -> Shown {
    let mut line = Line {
        out,
        length: 0,
        cut_at: 0,
    };
    let mut after_space = true; // a space at the start cannot be seen
    let mut left = name.len();

    for chunk in name.utf8_chunks() {
        for c in chunk.valid().chars() {
            left = left.saturating_sub(c.len_utf8());
            let hidden_space = c == ' ' && (after_space || left == 0);
            after_space = c == ' ';

            let fits = if is_plain(c) && !hidden_space {
                line.add(c.encode_utf8(&mut [0; 4]).as_bytes())
            } else {
                line.add_code(Code::Character(c))
            };
            if !fits {
                return line.cut();
            }
        }
        for byte in chunk.invalid() {
            left = left.saturating_sub(1);
            after_space = false;
            if !line.add_code(Code::Byte(*byte)) {
                return line.cut();
            }
        }
    }
    match line.length {
        0 => Shown::Nothing,
        length => Shown::Whole(length),
    }
}

/// Whether a character is shown as it is.
///
/// These 156 characters, and no others:
/// - U+0020 to U+007E, printable ASCII, except U+005C `\`, which starts a code
/// - U+00C0 to U+00FF, the letters `À` to `ÿ`, except the signs U+00D7 `×` and
///   U+00F7 `÷`
///
/// Every one of them
/// - can be seen, except the space, which `show` makes a code of where it cannot,
/// - is read from left to right and does not change the characters around it,
/// - is one character and not a letter with a loose accent, and
/// - has a picture of its own in Genode's font. `./test 2` looks in the font.
///
/// They are chosen one by one, not by what kind of character Unicode says they are.
/// Many letters look exactly like another letter. The next ones, `Ā` to `ſ`, are
/// left out because the font lacks 108 of the 128, and because some that it has
/// look like one on the list, such as `ı`.
///
/// This does not mean that no two of them look alike. According to Unicode's list
/// `0`/`O`, `1`/`I`/`l`/`|`, `p`/`þ`, `'`/`` ` ``, `Æ`/`AE` and `m`/`rn` may be
/// mistaken for each other, and only the font can help against that.
fn is_plain(c: char) -> bool {
    matches!(c, ' '..='~' | 'À'..='ÿ') && !matches!(c, '\\' | '×' | '÷')
}

/// Something that is not shown as it is.
enum Code {
    /// `\u{…}`
    Character(char),
    /// `\x{…}`, for a byte that is not text.
    Byte(u8),
}

struct Line<'a> {
    out: &'a mut [u8],
    length: usize,
    /// Where the name ends if it has to be cut: as far on as possible, but so that
    /// `CUT` still fits after it.
    ///
    /// It is known only afterwards that a name does not fit, and by then there may
    /// be no room for the mark. So `add` moves this place on as long as there is.
    /// Always true:
    /// - It lies between two whole pieces, never inside a character or a code.
    /// - `cut_at <= length`, so everything before it has been written.
    /// - `CUT` fits here, except when `out` is shorter than `CUT`. Then it is 0,
    ///   and nothing is shown.
    cut_at: usize,
}

impl Line<'_> {
    /// Adds all of the text, or nothing if it does not fit.
    fn add(&mut self, text: &[u8]) -> bool {
        let Some(end) = self.length.checked_add(text.len()) else {
            return false;
        };
        let Some(place) = self.out.get_mut(self.length..end) else {
            return false;
        };
        place.copy_from_slice(text);
        self.length = end;

        let room = self.out.get(end..).unwrap_or_default();
        if room.len() >= CUT.len() {
            self.cut_at = end;
        }
        true
    }

    /// Adds the code, or nothing if it does not fit.
    ///
    /// The bound follows from the range of `char` and the format of
    /// `escape_unicode()`. The assertion checks it when the tests run. In the
    /// program for Genode it has been optimised away, since it cannot fail:
    /// `./test 2` is red if any path to a panic is left.
    fn add_code(&mut self, code: Code) -> bool {
        let (kind, number) = match code {
            Code::Character(c) => (b'u', c),
            Code::Byte(byte) => (b'x', char::from(byte)),
        };
        let signs = number.escape_unicode(); // for example \u{202e}
        let length = signs.len();
        assert!(length <= LONGEST_CODE);

        let mut text = [0; LONGEST_CODE];
        for (place, sign) in text.iter_mut().zip(signs) {
            *place = sign.to_ascii_uppercase() as u8;
        }
        // The signs are always `\`, `u`, `{`, the digits and `}`. Only the letter
        // differs between the two kinds, and the loop has just made it a capital.
        text[1] = kind;
        text.get(..length).is_some_and(|text| self.add(text))
    }

    /// Goes back to `cut_at` and adds the mark, if there is room for it at all.
    fn cut(&mut self) -> Shown {
        self.length = self.cut_at;
        if self.add(CUT) {
            Shown::Cut(self.length)
        } else {
            Shown::Nothing
        }
    }
}
