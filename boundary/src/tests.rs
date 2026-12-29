use super::*;

fn step(loan: RawLoan, event: u32, request: u32) -> RawStep {
    logic_loan_step(loan, event, request)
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
                "FREE"
            ],
            0
        )
    );
}

#[test]
fn layout_is_what_the_header_says() {
    assert_eq!(size_of::<RawLoan>(), 8);
    assert_eq!(size_of::<RawStep>(), 16);
}

/// Each event and each action, with its number.
#[test]
fn events_and_actions_have_the_right_numbers() {
    let start = RawLoan {
        stage: 0,
        request: 0,
    };
    let run = |events: &[(u32, u32)]| {
        let mut last = RawStep {
            loan: start,
            action: 99,
            request: 99,
        };
        for &(event, request) in events {
            last = step(last.loan, event, request);
        }
        (
            last.action,
            last.request,
            last.loan.stage,
            last.loan.request,
        )
    };
    assert_eq!(run(&[(1, 0)]), (1, 1, 1, 1));
    assert_eq!(run(&[(1, 0), (6, 0)]), (2, 0, 0, 1));
    assert_eq!(run(&[(1, 0), (2, 1)]), (3, 0, 2, 1));
    assert_eq!(run(&[(1, 0), (3, 1)]), (4, 0, 0, 1));
    assert_eq!(run(&[(1, 0), (2, 1), (4, 0)]), (5, 0, 3, 1));
    assert_eq!(run(&[(1, 0), (2, 1), (4, 0), (5, 1)]), (6, 0, 0, 1));
    assert_eq!(run(&[(1, 0), (2, 7)]), (0, 0, 1, 1));
}

#[test]
fn an_unknown_event_changes_nothing() {
    let lent = RawLoan {
        stage: 2,
        request: 5,
    };
    for event in [0, 7, u32::MAX] {
        assert_eq!(
            step(lent, event, 5),
            RawStep {
                loan: lent,
                action: 0,
                request: 0
            }
        );
    }
}

#[test]
fn r14_a_damaged_loan_is_freed_and_ended() {
    let damaged = step(
        RawLoan {
            stage: 4,
            request: 5,
        },
        4,
        0,
    );
    assert_eq!(damaged.action, 6);
    assert_eq!(step(damaged.loan, 1, 0).action, 4);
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
