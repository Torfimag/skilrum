//! Where the viewer calls the Rust code that makes rows of a file.
//!
//! The viewer is not trusted. This is a crate of its own, so that nothing here can
//! change the program code of the trusted core: the compiler sees one crate with all
//! it uses at a time, and what it does with one function depends on the others.

#![cfg_attr(not(test), no_std)]

use text::{ROOM, Row};

/// A file inside a copy from the broker. Same layout as `Text::File` in `text.h`.
#[repr(C)]
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct RawFile {
    pub start: *const u8,
    pub length: usize,
}

/// One row. Same layout as `Text::Row` in `text.h`.
#[repr(C)]
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct RawRow {
    pub next: usize,
    pub length: usize,
    pub text: [u8; ROOM],
}

const NO_FILE: RawFile = RawFile {
    start: core::ptr::null(),
    length: 0,
};

/// Returns nothing if the pointer is null or the length impossible.
///
/// # Safety
///
/// Otherwise there must be that many bytes to read, for as long as the result is
/// used, and nobody may change them. The broker has promised that nobody can change
/// a copy that is lent: it is sealed. If the copy is taken back in the middle of a
/// call the kernel stops the viewer, so nothing wrong is ever read.
unsafe fn bytes<'a>(start: *const u8, length: usize) -> &'a [u8] {
    if start.is_null() || length > isize::MAX as usize {
        return &[];
    }
    // SAFETY: not null and not too long. The caller promises the rest.
    unsafe { core::slice::from_raw_parts(start, length) }
}

/// See `text::open`.
///
/// # Safety
///
/// `copy` must point to `size` bytes, as described at `bytes`.
// SAFETY: no other function in the program has this name.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn text_open(copy: *const u8, size: usize) -> RawFile {
    // SAFETY: the caller promises what `bytes` needs.
    let copy = unsafe { bytes(copy, size) };
    text::open(copy).map_or(NO_FILE, |file| RawFile {
        start: file.as_ptr(),
        length: file.len(),
    })
}

/// See `text::Row::read`.
///
/// # Safety
///
/// `file` must come from `text_open`, and the copy must still be there.
// SAFETY: no other function in the program has this name.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn text_row(file: RawFile, start: usize) -> RawRow {
    // SAFETY: the caller promises what `bytes` needs.
    let row = Row::read(unsafe { bytes(file.start, file.length) }, start);
    let mut text = [0; ROOM];
    for (to, from) in text.iter_mut().zip(row.text()) {
        *to = *from;
    }
    RawRow {
        next: row.next,
        length: row.text().len(),
        text,
    }
}

/// See `text::up`.
///
/// # Safety
///
/// As for `text_row`.
// SAFETY: no other function in the program has this name.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn text_up(file: RawFile, start: usize, rows: usize) -> usize {
    // SAFETY: the caller promises what `bytes` needs.
    text::up(unsafe { bytes(file.start, file.length) }, start, rows)
}

/// See `text::down`.
///
/// # Safety
///
/// As for `text_row`.
// SAFETY: no other function in the program has this name.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn text_down(file: RawFile, start: usize, rows: usize) -> usize {
    // SAFETY: the caller promises what `bytes` needs.
    text::down(unsafe { bytes(file.start, file.length) }, start, rows)
}

/// It must not be able to panic, see the same function in the crate `boundary`.
#[cfg(not(test))]
#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    unsafe extern "C" {
        fn the_logic_can_panic() -> !;
    }
    // SAFETY: never runs, because a program that contains this call is never made.
    unsafe { the_logic_can_panic() }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn header_and_rust_use_the_same_numbers() {
        let header = include_str!("../include/text.h");
        assert!(header.contains(&format!("COLUMNS = {}, ROOM = {ROOM};", text::COLUMNS)));
        assert!(header.contains("MAX_FILE = 1024*1024, HEADER = 8;"));
        assert_eq!(text::MAX_FILE, 1024 * 1024);
        assert_eq!(size_of::<RawFile>(), 16);
        assert_eq!(size_of::<RawRow>(), 16 + ROOM);
    }

    #[test]
    fn a_copy_goes_through_unharmed() {
        let copy = b"\x01\0\0\0\x0A\0\0\0one\ntw\xFF\nx\0\0";
        // SAFETY: `copy` lives until the end and nobody changes it.
        unsafe {
            let file = text_open(copy.as_ptr(), copy.len());
            assert_eq!(file.start, copy[8..].as_ptr());
            assert_eq!(file.length, 10);

            let row = text_row(file, 4);
            assert_eq!(row.next, 8);
            assert_eq!(&row.text[..row.length], br"tw\x{FF}");
            assert_eq!(row.text[row.length..], [0; ROOM][row.length..]);

            assert_eq!(text_down(file, 0, 2), 8);
            assert_eq!(text_up(file, 8, 1), 4);
        }
    }

    #[test]
    fn a_null_pointer_or_an_impossible_length_is_no_file() {
        let copy = [1, 0, 0, 0, 0, 0, 0, 0];
        let too_long = isize::MAX as usize + 1;
        // SAFETY: the functions must return before they use the bad argument.
        unsafe {
            assert_eq!(text_open(core::ptr::null(), 8), NO_FILE);
            assert_eq!(text_open(copy.as_ptr(), too_long), NO_FILE);
            assert_eq!(text_open(copy.as_ptr(), 7), NO_FILE);
            for start in [0, 5] {
                let row = text_row(NO_FILE, start);
                assert_eq!((row.next, row.length), (start, 0));
            }
            assert_eq!(text_up(NO_FILE, 5, 1), 0);
            assert_eq!(text_down(NO_FILE, 5, 1), 0);
        }
    }
}
