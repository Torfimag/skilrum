//! Turns a file into rows of text for the viewer.
//!
//! No standard library, no memory allocation and no `unsafe`, like `logic`. But this
//! is not a part of the trusted core. The viewer may be taken over by whoever wrote
//! the file, and the rules in `docs/regler.md` hold all the same. What this code is
//! careful about protects only the viewer: that it can show any file at all without
//! stopping, and that the user sees when a file is not plain text.
//!
//! The file is never copied or changed. A place in it is the number of bytes before
//! it, and the viewer remembers only one: where the first row on the screen starts.
//! So it needs no more memory for a long file than for a short one.

#![no_std]

/// The most characters in a row.
pub const COLUMNS: usize = 80;

/// The longest file the broker lends (rule R6).
pub const MAX_FILE: usize = 1024 * 1024;

/// The most bytes in a row. Genode's label takes 199 and throws away the rest without
/// a word. Only a row with many signs like `€`, of three bytes each, comes near.
pub const ROOM: usize = 192;

/// How the copy begins. Another version may look different in every other way.
const VERSION: u32 = 1;

const TAB: usize = 8;

/// The length of the longest code, `\u{10FFFF}`. There must always be room for one
/// in an empty row, or the row would never get any further.
const LONGEST_CODE: usize = 10;
const _: () = assert!(LONGEST_CODE <= COLUMNS && TAB <= COLUMNS && COLUMNS <= ROOM);

/// Returns the file in a copy from the broker, or `None` if it is not as it should.
///
/// A copy is a version and a length, four bytes each with the lowest first, and then
/// the file. After that comes whatever is left of the last page. The length is
/// compared with the memory that is really there before anything is read by it.
pub fn open(copy: &[u8]) -> Option<&[u8]> {
    let (version, rest) = copy.split_first_chunk()?;
    let (length, rest) = rest.split_first_chunk()?;
    if u32::from_le_bytes(*version) != VERSION {
        return None;
    }
    let length = usize::try_from(u32::from_le_bytes(*length)).ok()?;
    if length > MAX_FILE {
        return None;
    }
    rest.get(..length)
}

/// One row, as it is shown.
///
/// A row ends where the line does, after [`COLUMNS`] characters, or before something
/// that there is no room for.
pub struct Row {
    /// Where the next row starts. Always further on, except at the end of the file.
    pub next: usize,
    room: [u8; ROOM],
    length: usize,
}

impl Row {
    /// Reads the row that starts here. At the end of the file it is empty.
    pub fn read(file: &[u8], start: usize) -> Self {
        let mut row = Self {
            next: start,
            room: [0; ROOM],
            length: 0,
        };
        let mut column = 0;
        while let Some((piece, size)) = file.get(row.next..).and_then(Piece::first) {
            let width = piece.width(column);
            let end = width.saturating_add(column);
            // Only a plain character takes more than one byte in each column.
            let bytes = match piece {
                Piece::Plain(c) => c.len_utf8(),
                _ => width,
            };
            if end > COLUMNS || bytes > ROOM.saturating_sub(row.length) {
                break;
            }
            column = end;
            row.next = row.next.saturating_add(size);
            match piece {
                Piece::EndOfLine => break,
                Piece::Spaces(_) => (0..width).for_each(|_| row.add(' ')),
                Piece::Plain(c) => row.add(c),
                Piece::Code(kind, number) => row.add_code(kind, number),
            }
        }
        row
    }

    /// The text of the row. Always valid UTF-8, without line feeds and the like.
    pub fn text(&self) -> &[u8] {
        self.room.get(..self.length).unwrap_or_default()
    }

    /// The caller has checked that there is room.
    fn add(&mut self, c: char) {
        for byte in c.encode_utf8(&mut [0; 4]).bytes() {
            if let Some(place) = self.room.get_mut(self.length) {
                *place = byte;
                self.length = self.length.saturating_add(1);
            }
        }
    }

    fn add_code(&mut self, kind: Kind, number: char) {
        // `\u{202e}` with small letters. Only the digits are taken from it.
        for (i, sign) in number.escape_unicode().enumerate() {
            let sign = match (i, kind) {
                (1, Kind::Byte) => 'x',
                (1, Kind::Character) => 'u',
                _ => sign.to_ascii_uppercase(),
            };
            self.add(sign);
        }
    }
}

/// The next thing in a file.
enum Piece {
    EndOfLine,
    /// Up to the next column that can be divided by this number.
    Spaces(usize),
    Plain(char),
    /// Not shown as it is: `\u{202E}` for a character, `\x{FF}` for a byte.
    Code(Kind, char),
}

#[derive(Clone, Copy)]
enum Kind {
    Character,
    Byte,
}

impl Piece {
    /// Returns the first piece and how many bytes it takes. `None` if there is none.
    fn first(file: &[u8]) -> Option<(Self, usize)> {
        // A character takes at most four bytes, so there is no reason to look further.
        let near = file.get(..4).unwrap_or(file);
        let chunk = near.utf8_chunks().next()?;
        let Some(c) = chunk.valid().chars().next() else {
            // A byte that is not text. If more follow they get codes of their own.
            let byte = char::from(*near.first()?);
            return Some((Self::Code(Kind::Byte, byte), 1));
        };
        let piece = match c {
            '\n' => Self::EndOfLine,
            '\r' if near.get(1) == Some(&b'\n') => return Some((Self::EndOfLine, 2)),
            '\t' => Self::Spaces(TAB),
            // A space where a line must not be broken.
            '\u{A0}' => Self::Spaces(1),
            c if is_plain(c) => Self::Plain(c),
            c => Self::Code(Kind::Character, c),
        };
        Some((piece, c.len_utf8()))
    }

    /// How many columns it takes.
    fn width(&self, column: usize) -> usize {
        match self {
            Self::EndOfLine => 0,
            Self::Spaces(step) => step - column % step,
            Self::Plain(_) => 1,
            Self::Code(_, number) => number.escape_unicode().len(),
        }
    }
}

/// Whether a character is shown as it is. The others become codes.
///
/// Genode's font has a picture for every one of these, which `./test 2` checks. The
/// list is longer than the one for file names in `logic`, where a character is left
/// out if it can be mistaken for another. Here it is enough that it can be seen.
///
/// A backslash is shown as itself, not as a code, even though that makes the display
/// not reversible: a file that literally holds the five characters `\x{FF}` then looks
/// the same as a single byte 0xFF shown as a code. This is a deliberate choice
/// (2026-12-31): escaping every backslash would make ordinary text and paths (e.g.
/// Windows paths) noisier, and nothing can be hidden by the ambiguity, since a real
/// control character or odd byte is still shown as a visible code either way.
fn is_plain(c: char) -> bool {
    matches!(c, ' '..='~' | '¡'..='ÿ' | '–' | '—' | '‘' | '’' | '“' | '”' | '„' | '•' | '…' | '€')
        && c != '\u{AD}'
}

/// Returns where the row starts that is this many rows above, or the first row.
///
/// Rows can only be counted from the start of the file, so that is what this does. At
/// the end of the longest file it takes about 40 ms on an ordinary computer.
pub fn up(file: &[u8], start: usize, rows: usize) -> usize {
    let mut above: usize = 0;
    let mut place = 0;
    while place < start.min(file.len()) {
        place = Row::read(file, place).next;
        above = above.saturating_add(1);
    }
    down(file, 0, above.saturating_sub(rows))
}

/// Returns where the row starts that is this many rows below, or the end of the file.
pub fn down(file: &[u8], start: usize, rows: usize) -> usize {
    let mut start = start.min(file.len());
    for _ in 0..rows {
        if start >= file.len() {
            break;
        }
        start = Row::read(file, start).next;
    }
    start
}
