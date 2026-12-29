//! Shows a file name without misleading the user (rule R8).
//!
//! A character is shown as it is only if it is on a short list. Everything else
//! becomes a code: `\u{202E}` for a character, `\x{FF}` for a byte that is not
//! text. The backslash itself is a code too, so a name cannot imitate one, and
//! two different names never give the same text unless they are cut.
//!
//! The text can still be hard to read right. `0` and `O`, or `1`, `l` and `I`, are
//! told apart only by a font that draws them differently, so the choice of font
//! is a part of the protection.

/// Ends a name that did not fit. It is not on the list of characters shown as
/// they are, so a name that contains it cannot pass for a cut one.
const CUT: &[u8] = "…".as_bytes();

/// The length of the longest code, `\u{10FFFF}`.
pub const LONGEST_CODE: usize = 10;

/// Writes the name to `out` as text and returns the length.
///
/// Returns 0 if there is nothing to show or no room even for the mark of a cut
/// name. The caller must then treat the file as impossible to show.
pub fn show(name: &[u8], out: &mut [u8]) -> usize {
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
    line.length
}

/// Whether a character can be shown as it is.
///
/// The list is short on purpose. It holds printable ASCII and the Latin letters
/// up to `ÿ`, which are enough for the Nordic and most of the western languages,
/// Icelandic among them. A character may be on it only if
/// - it can be seen and does not affect the ones around it, and
/// - Genode's font (Bitstream Vera) has it, as rule R8 demands.
///
/// The next letters, `Ā` to `ſ`, are therefore not here. The font lacks 108 of
/// those 128, and some that it has cannot be told from a letter in the list, such
/// as `ı`. `×` and `÷` are signs, not letters, and `×` looks like an x.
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
    ///   and `cut` shows nothing.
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
    /// Nothing about the input is taken for granted. The type allows no other kind
    /// and no number above 10FFFF. The compiler proves the assertion: if it could
    /// fail there would be a panic left in the program, and then `./test 2` is red.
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
        text[1] = kind;
        text.get(..length).is_some_and(|text| self.add(text))
    }

    /// Goes back to `cut_at` and adds the mark. Returns the length, or 0 if there is
    /// no room for the mark at all.
    fn cut(&mut self) -> usize {
        self.length = self.cut_at;
        if self.add(CUT) { self.length } else { 0 }
    }
}
