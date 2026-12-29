use super::*;

const NONE: RawId = RawId {
    viewer: 0,
    request: 0,
};

fn id(viewer: u32, request: u32) -> RawId {
    RawId { viewer, request }
}

fn show(name: &[u8], out: &mut [u8]) -> usize {
    // SAFETY: both come from slices, which cannot overlap.
    unsafe { logic_show_name(name.as_ptr(), name.len(), out.as_mut_ptr(), out.len()) }
}

/// The numbers in the C++ header must be the ones used here.
#[test]
fn header_and_rust_use_the_same_numbers() {
    let header: String = include_str!("../include/logic.h")
        .chars()
        .filter(|c| !c.is_whitespace())
        .collect();
    let part = |name: &str| {
        let start = header.find(name).unwrap() + name.len();
        header[start..].split('}').next().unwrap()
    };
    // The comments are gone when only NAME=NUMBER is kept.
    let numbers = |text: &str| -> Vec<(String, u32)> {
        text.split(['{', ',', '/', '*'])
            .filter_map(|entry| entry.split_once('='))
            .map(|(name, number)| (name.to_string(), number.parse().unwrap()))
            .collect()
    };
    let expected = |names: &[&str], first: u32| -> Vec<(String, u32)> {
        names.iter().map(|n| n.to_string()).zip(first..).collect()
    };
    assert_eq!(
        numbers(part("enumclassEvent:unsigned")),
        expected(
            &[
                "ASK",
                "CONFIRM",
                "DECLINE",
                "TAKE_BACK",
                "TIME_UP",
                "FREED",
                "VIEWER_GONE"
            ],
            1
        )
    );
    assert_eq!(
        numbers(part("enumclassAction:unsigned")),
        expected(
            &[
                "NOTHING",
                "OPEN_PICKER",
                "CLOSE_PICKER",
                "LEND",
                "REFUSE",
                "NOTIFY",
                "FREE",
                "SHOW_REMOVED"
            ],
            0
        )
    );
}

#[test]
fn layout_is_what_the_header_says() {
    assert_eq!(size_of::<RawLoan>(), 12);
    assert_eq!(size_of::<RawStep>(), 24);
}

/// Each event and each action, with its number and who it is about.
#[test]
fn events_and_actions_have_the_right_numbers() {
    // Runs the events and gives the last action, its id and the state.
    let run = |events: &[(u32, RawId)]| {
        let mut loan = RawLoan {
            stage: 0,
            now: NONE,
        };
        let mut last = (99, NONE, 99, NONE);
        for &(event, about) in events {
            let step = logic_loan_step(loan, event, about);
            loan = step.loan;
            last = (step.action, step.id, loan.stage, loan.now);
        }
        last
    };
    let (ask, a, idle) = ((1, id(9, 0)), id(9, 1), id(0, 1));
    let (confirm, take_back) = ((2, a), (4, a));
    let (time_up, freed, gone) = ((5, a), (6, a), (7, id(9, 0)));

    assert_eq!(run(&[ask]), (1, a, 1, a));
    assert_eq!(run(&[ask, gone]), (2, a, 0, idle));
    assert_eq!(run(&[ask, confirm]), (3, a, 2, a));
    assert_eq!(run(&[ask, (3, a)]), (4, a, 0, idle));
    assert_eq!(run(&[ask, (1, id(8, 5))]), (4, id(8, 0), 1, a));
    assert_eq!(run(&[ask, confirm, take_back]), (5, a, 3, a));
    assert_eq!(run(&[ask, confirm, take_back, time_up]), (6, a, 4, a));
    assert_eq!(
        run(&[ask, confirm, take_back, time_up, freed]),
        (7, a, 0, idle)
    );
    for wrong in [id(9, 2), id(8, 1)] {
        assert_eq!(run(&[ask, (2, wrong)]), (0, NONE, 1, a));
        assert_eq!(run(&[ask, confirm, (4, wrong)]), (0, NONE, 2, a));
    }
}

#[test]
fn r10_the_time_limit_reaches_the_shell() {
    assert_eq!(logic_time_to_let_go_ms(), 500);
}

#[test]
fn an_unknown_event_changes_nothing() {
    let loan = RawLoan {
        stage: 2,
        now: id(9, 5),
    };
    for event in [0, 8, u32::MAX] {
        let expected = RawStep {
            loan,
            action: 0,
            id: NONE,
        };
        assert_eq!(logic_loan_step(loan, event, id(9, 5)), expected);
    }
}

/// Also when the numbers are such that the event would have lent the file.
#[test]
fn r14_a_damaged_loan_is_freed_and_ended() {
    for (stage, now) in [
        (5, id(9, 5)),
        (1, NONE),
        (1, id(9, 0)),
        (1, id(0, 5)),
        (0, id(9, 5)),
    ] {
        let damaged = logic_loan_step(RawLoan { stage, now }, 2, now);
        assert_eq!((damaged.action, damaged.id), (6, NONE));
        let next = logic_loan_step(damaged.loan, 1, id(9, 0));
        assert_eq!((next.action, next.id), (4, id(9, 0)));
    }
}

#[test]
fn r8_a_name_goes_through_unharmed() {
    let mut out = [0; 64];
    let length = show("å\u{202E}.txt".as_bytes(), &mut out);
    assert_eq!(&out[..length], r"å\u{202E}.txt".as_bytes());
}

#[test]
fn a_null_pointer_or_an_impossible_length_shows_nothing() {
    let name = [b'a'; 4];
    let mut out = [7; 4];
    let null = core::ptr::null();
    let too_long = isize::MAX as usize + 1;
    // SAFETY: the function must return before it uses the bad argument.
    unsafe {
        assert_eq!(logic_show_name(null, 4, out.as_mut_ptr(), 4), 0);
        assert_eq!(
            logic_show_name(name.as_ptr(), 4, core::ptr::null_mut(), 4),
            0
        );
        assert_eq!(
            logic_show_name(name.as_ptr(), too_long, out.as_mut_ptr(), 4),
            0
        );
        assert_eq!(
            logic_show_name(name.as_ptr(), 4, out.as_mut_ptr(), too_long),
            0
        );
    }
    assert_eq!(out, [7; 4]);
}
