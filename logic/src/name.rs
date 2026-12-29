//! Shows a file name without misleading the user (rule R8).
//!
//! A character is shown as it is only if it is on a short list. Everything else
//! becomes a code: `\u{202E}` for a character, `\x{FF}` for a byte that is not
//! text. The backslash itself is a code too, so a name cannot imitate one, and
//! two different names never look the same unless they are cut.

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
                line.add_code(b'u', c.into())
            };
            if !fits {
                return line.cut();
            }
        }
        for byte in chunk.invalid() {
            left = left.saturating_sub(1);
            after_space = false;
            if !line.add_code(b'x', (*byte).into()) {
                return line.cut();
            }
        }
    }
    line.length
}

/// Letters, digits and signs that the standard font has and that are hard to
/// mistake for something else: ASCII and the Latin letters of Europe.
fn is_plain(c: char) -> bool {
    matches!(c, ' '..='~' | 'À'..='ſ') && c != '\\'
}

struct Line<'a> {
    out: &'a mut [u8],
    length: usize,
    /// The last place where the mark of a cut name still fits.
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

    /// Adds `\u{…}` or `\x{…}` with the number in hexadecimal.
    fn add_code(&mut self, kind: u8, number: u32) -> bool {
        let mut code = [0; LONGEST_CODE];
        let mut line = Line {
            out: &mut code,
            length: 0,
            cut_at: 0,
        };
        line.add(&[b'\\', kind, b'{']);
        let mut started = false;
        for shift in [20, 16, 12, 8, 4, 0] {
            let digit = (number >> shift) & 0xF;
            started |= digit != 0 || shift == 0;
            if started {
                line.add(&[hex(digit)]);
            }
        }
        line.add(b"}");
        let length = line.length;
        code.get(..length).is_some_and(|code| self.add(code))
    }

    /// Goes back to where the mark fits, and adds it.
    fn cut(&mut self) -> usize {
        self.length = self.cut_at;
        if self.add(CUT) { self.length } else { 0 }
    }
}

fn hex(digit: u32) -> u8 {
    *b"0123456789ABCDEF".get(digit as usize).unwrap_or(&b'?')
}
