//! Which files may be lent (rule R6), at every limit and for every kind.

use logic::file::{Answer, MAX_SIZE, judge};

#[test]
fn r6_a_file_of_up_to_one_megabyte_may_be_lent() {
    assert_eq!(MAX_SIZE, 1_048_576);
    // Every size there is, and more than twice the largest one.
    for size in 1..=3 * MAX_SIZE {
        let expected = if size <= 1_048_576 {
            Answer::Lend
        } else {
            Answer::TooBig
        };
        assert_eq!(judge(true, size), expected, "{size} bytes");
    }
}

/// Sizes where a number could wrap around, or lose its upper half.
#[test]
fn r6_a_size_that_cannot_be_right_is_too_big() {
    for bit in 21..64 {
        for size in [1 << bit, (1 << bit) + 1, (1 << bit) - 1 + (1 << bit)] {
            assert_eq!(judge(true, size), Answer::TooBig, "{size} bytes");
        }
    }
}

/// Pipes and other special files look like files without content.
#[test]
fn r14_a_file_without_content_is_never_opened() {
    assert_eq!(judge(true, 0), Answer::Empty);
}

/// Whatever size the file server says that it has.
#[test]
fn r6_a_link_or_a_folder_is_never_opened() {
    for size in [0, 1, 5, 4096, MAX_SIZE, MAX_SIZE + 1, u64::MAX] {
        assert_eq!(judge(false, size), Answer::NotAFile, "{size} bytes");
    }
}
