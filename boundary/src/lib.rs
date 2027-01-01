//! Where the C++ shell calls the Rust logic. The only Rust with `unsafe`.
//!
//! This code trusts the shell to follow `include/logic.h`, but nothing that the
//! shell passes on from a viewer or a disk. It holds no state and keeps no
//! pointers after a call.

#![cfg_attr(not(test), no_std)]

use logic::file::{self, Answer};
use logic::loan::{Action, Event, Id, Loan, TIME_TO_LET_GO_MS};
use logic::name::{self, Shown};

/// Which viewer and request. Same layout as `Logic::Id` in `logic.h`.
#[repr(C)]
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct RawId {
    pub viewer: u32,
    pub request: u32,
}

/// The loan as the shell keeps it. Same layout as `Logic::Loan` in `logic.h`.
#[repr(C)]
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct RawLoan {
    pub stage: u32,
    pub now: RawId,
}

/// The new loan and what to do. Same layout as `Logic::Step` in `logic.h`.
#[repr(C)]
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct RawStep {
    pub loan: RawLoan,
    pub action: u32,
    /// Which viewer and request the action is about.
    pub id: RawId,
}

/// What `out` holds. Same layout as `Logic::Shown` in `logic.h`.
#[repr(C)]
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct RawShown {
    pub kind: u32,
    pub length: usize,
}

const NOTHING: RawShown = RawShown { kind: 0, length: 0 };

impl From<RawId> for Id {
    fn from(RawId { viewer, request }: RawId) -> Self {
        Self { viewer, request }
    }
}

impl From<Id> for RawId {
    fn from(Id { viewer, request }: Id) -> Self {
        Self { viewer, request }
    }
}

/// Everything is passed by value, so there is no pointer that can be wrong.
// SAFETY: no other function in the program has this name.
#[unsafe(no_mangle)]
pub extern "C" fn logic_loan_step(loan: RawLoan, event: u32, id: RawId) -> RawStep {
    let Some(mut state) = Loan::from_raw(loan.stage, loan.now.into()) else {
        // The shell's memory is damaged. Take back what is lent, whoever has it,
        // and grant nothing more.
        return raw_step(Loan::ENDED, Action::Free(Id::default()));
    };
    let viewer = id.viewer;
    let id = id.into();
    let event = match event {
        1 => Event::Ask { viewer },
        2 => Event::Confirm(id),
        3 => Event::Decline(id),
        4 => Event::Copied(id),
        5 => Event::CopyFailed(id),
        6 => Event::TakeBack(id),
        7 => Event::TimeUp(id),
        8 => Event::Freed(id),
        9 => Event::ViewerGone { viewer },
        _ => return raw_step(state, Action::Nothing),
    };
    let action = state.step(event);
    raw_step(state, action)
}

fn raw_step(loan: Loan, action: Action) -> RawStep {
    let (stage, now) = loan.to_raw();
    let (action, id) = match action {
        Action::Nothing => (0, Id::default()),
        Action::OpenPicker(id) => (1, id),
        Action::ClosePicker(id) => (2, id),
        Action::Copy(id) => (3, id),
        Action::Lend(id) => (4, id),
        Action::Refuse(id) => (5, id),
        Action::Notify(id) => (6, id),
        Action::Free(id) => (7, id),
        Action::ShowRemoved(id) => (8, id),
    };
    RawStep {
        loan: RawLoan {
            stage,
            now: now.into(),
        },
        action,
        id: id.into(),
    }
}

/// See `logic::loan::TIME_TO_LET_GO_MS`.
// SAFETY: no other function in the program has this name.
#[unsafe(no_mangle)]
pub extern "C" fn logic_time_to_let_go_ms() -> u32 {
    TIME_TO_LET_GO_MS
}

/// See `logic::file::judge`. The answer is a `Logic::File` in `logic.h`. Any other
/// number than 1 for `ordinary` means that it is not an ordinary file.
// SAFETY: no other function in the program has this name.
#[unsafe(no_mangle)]
pub extern "C" fn logic_judge_file(ordinary: u32, size: u64) -> u32 {
    match file::judge(ordinary == 1, size) {
        Answer::Lend => 0,
        Answer::NotAFile => 1,
        Answer::Empty => 2,
        Answer::TooBig => 3,
    }
}

/// See `logic::name::show`. Shows nothing if a pointer is null.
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
) -> RawShown {
    const MAX: usize = isize::MAX as usize;
    if name.is_null() || out.is_null() || name_len > MAX || out_len > MAX {
        return NOTHING;
    }
    // SAFETY: not null and not too long, as checked above. The caller promises
    // that the bytes can be read and that nobody changes them.
    let name = unsafe { core::slice::from_raw_parts(name, name_len) };
    // SAFETY: as above, and the caller promises that it does not overlap `name`.
    // The logic only writes to it, so it does not matter what it holds before.
    let out = unsafe { core::slice::from_raw_parts_mut(out, out_len) };
    match name::show(name, out) {
        Shown::Nothing => NOTHING,
        Shown::Whole(length) => RawShown { kind: 1, length },
        Shown::Cut(length) => RawShown { kind: 2, length },
    }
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
