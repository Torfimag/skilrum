//! Where the C++ shell calls the Rust logic. The only Rust with `unsafe`.
//!
//! This code trusts the shell to follow `include/logic.h`, but nothing that the
//! shell passes on from a viewer or a disk. It holds no state and keeps no
//! pointers after a call.

#![cfg_attr(not(test), no_std)]

use logic::loan::{Action, Event, Loan};
use logic::name;

/// The loan as the shell keeps it. Same layout as `Logic::Loan` in `logic.h`.
#[repr(C)]
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct RawLoan {
    pub stage: u32,
    pub request: u32,
}

/// The new loan and what to do. Same layout as `Logic::Step` in `logic.h`.
#[repr(C)]
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct RawStep {
    pub loan: RawLoan,
    pub action: u32,
    /// The number to open the picker for, otherwise 0.
    pub request: u32,
}

/// Everything is passed by value, so there is no pointer that can be wrong.
// SAFETY: no other function in the program has this name.
#[unsafe(no_mangle)]
pub extern "C" fn logic_loan_step(loan: RawLoan, event: u32, request: u32) -> RawStep {
    let Some(mut state) = Loan::from_raw(loan.stage, loan.request) else {
        // The shell's memory is damaged. Take the file back and grant nothing more.
        return raw_step(Loan::ENDED, Action::Free);
    };
    let event = match event {
        1 => Event::Ask,
        2 => Event::Confirm(request),
        3 => Event::Decline(request),
        4 => Event::TakeBack,
        5 => Event::TimeUp(request),
        6 => Event::ViewerGone,
        _ => return raw_step(state, Action::Nothing),
    };
    let action = state.step(event);
    raw_step(state, action)
}

fn raw_step(loan: Loan, action: Action) -> RawStep {
    let (stage, request) = loan.to_raw();
    let (action, number) = match action {
        Action::Nothing => (0, 0),
        Action::OpenPicker(number) => (1, number),
        Action::ClosePicker => (2, 0),
        Action::Lend => (3, 0),
        Action::Refuse => (4, 0),
        Action::Notify => (5, 0),
        Action::Free => (6, 0),
    };
    RawStep {
        loan: RawLoan { stage, request },
        action,
        request: number,
    }
}

/// See `logic::name::show`. Returns 0 if a pointer is null.
///
/// # Safety
///
/// `name` must point to `name_len` bytes that can be read, and `out` to `out_len`
/// bytes that can be written. They must not overlap, and nobody else may change
/// them during the call. A name in memory shared with another program must
/// therefore be copied first.
// SAFETY: no other function in the program has this name.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn logic_show_name(
    name: *const u8,
    name_len: usize,
    out: *mut u8,
    out_len: usize,
) -> usize {
    const MAX: usize = isize::MAX as usize;
    if name.is_null() || out.is_null() || name_len > MAX || out_len > MAX {
        return 0;
    }
    // SAFETY: not null and not too long, as checked above. The caller promises
    // that the bytes can be read and that nobody changes them.
    let name = unsafe { core::slice::from_raw_parts(name, name_len) };
    // SAFETY: as above, and the caller promises that it does not overlap `name`.
    // The logic only writes to it, so it does not matter what it holds before.
    let out = unsafe { core::slice::from_raw_parts_mut(out, out_len) };
    name::show(name, out)
}

/// The logic must not be able to panic. This function calls one that does not
/// exist, so if the compiler finds a way here the program cannot be linked.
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
mod tests;
