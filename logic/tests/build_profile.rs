//! Checks the build settings we depend on. Must run in debug and in release.

use std::hint::black_box;

#[test]
#[should_panic(expected = "overflow")]
fn integer_overflow_is_caught() {
    let largest = black_box(u8::MAX);
    black_box(largest + black_box(1));
}
