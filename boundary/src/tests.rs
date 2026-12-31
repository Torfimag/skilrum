use super::*;

const NONE: RawId = RawId {
    viewer: 0,
    request: 0,
};

fn id(viewer: u32, request: u32) -> RawId {
    RawId { viewer, request }
}

fn show(name: &[u8], out: &mut [u8]) -> RawShown {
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
                "COPIED",
                "COPY_FAILED",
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
                "COPY",
                "LEND",
                "REFUSE",
                "NOTIFY",
                "FREE",
                "SHOW_REMOVED"
            ],
            0
        )
    );
    assert_eq!(
        numbers(part("enumclassKind:unsigned")),
        expected(&["NOTHING", "WHOLE", "CUT"], 0)
    );
    assert_eq!(
        numbers(part("enumclassFile:unsigned")),
        expected(&["MAY_BE_LENT", "NOT_A_FILE", "EMPTY", "TOO_BIG"], 0)
    );
    let room = format!("ROOM_PER_BYTE={};", name::ROOM_PER_BYTE);
    assert!(header.contains(&room));
}

#[test]
fn layout_is_what_the_header_says() {
    assert_eq!(size_of::<RawLoan>(), 12);
    assert_eq!(size_of::<RawStep>(), 24);
    assert_eq!(size_of::<RawShown>(), 16);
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
    let (yes, no, copied, failed) = ((2, a), (3, a), (4, a), (5, a));
    let (click, time_up, freed, gone) = ((6, a), (7, a), (8, a), (9, id(9, 0)));

    assert_eq!(run(&[ask]), (1, a, 1, a));
    assert_eq!(run(&[ask, gone]), (2, a, 2, a));
    assert_eq!(run(&[ask, gone, no]), (0, NONE, 0, idle));
    assert_eq!(run(&[ask, yes]), (3, a, 3, a));
    assert_eq!(run(&[ask, yes, copied]), (4, a, 4, a));
    assert_eq!(run(&[ask, yes, failed]), (5, a, 0, idle));
    assert_eq!(run(&[ask, no]), (5, a, 0, idle));
    assert_eq!(run(&[ask, (1, id(8, 5))]), (5, id(8, 0), 1, a));
    assert_eq!(run(&[ask, yes, copied, click]), (6, a, 5, a));
    assert_eq!(run(&[ask, yes, copied, click, time_up]), (7, a, 6, a));
    let whole = [ask, yes, copied, click, time_up, freed];
    assert_eq!(run(&whole), (8, a, 0, idle));
    for wrong in [id(9, 2), id(8, 1)] {
        assert_eq!(run(&[ask, (2, wrong)]), (0, NONE, 1, a));
        assert_eq!(run(&[ask, yes, copied, (6, wrong)]), (0, NONE, 4, a));
    }
}

#[test]
fn r10_the_time_limit_reaches_the_shell() {
    assert_eq!(logic_time_to_let_go_ms(), 500);
}

/// Each answer, with its number.
#[test]
fn r6_the_answer_about_a_file_reaches_the_shell() {
    const MAX: u64 = file::MAX_SIZE;
    for (ordinary, size, answer) in [
        (1, 1, 0),
        (1, MAX, 0),
        (1, MAX + 1, 3),
        (1, (1 << 32) + 1, 3),
        (1, u64::MAX, 3),
        (1, 0, 2),
        (0, 1, 1),
        (0, 0, 1),
        (2, 1, 1),
        (u32::MAX, 1, 1),
    ] {
        assert_eq!(
            logic_judge_file(ordinary, size),
            answer,
            "{ordinary} {size}"
        );
    }
}

#[test]
fn an_unknown_event_changes_nothing() {
    let loan = RawLoan {
        stage: 4,
        now: id(9, 5),
    };
    for event in [0, 10, u32::MAX] {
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
        (7, id(9, 5)),
        (1, NONE),
        (1, id(9, 0)),
        (1, id(0, 5)),
        (0, id(9, 5)),
    ] {
        let damaged = logic_loan_step(RawLoan { stage, now }, 2, now);
        assert_eq!((damaged.action, damaged.id), (7, NONE));
        let next = logic_loan_step(damaged.loan, 1, id(9, 0));
        assert_eq!((next.action, next.id), (5, id(9, 0)));
    }
}

#[test]
fn r8_a_name_goes_through_unharmed() {
    let name = "å\u{202E}.txt".as_bytes();
    let whole = r"å\u{202E}.txt".as_bytes();
    let mut out = [0; 64];
    let shown = show(name, &mut out);
    let length = whole.len();
    assert_eq!(shown, RawShown { kind: 1, length });
    assert_eq!(&out[..length], whole);

    let shown = show(name, &mut out[..length - 1]);
    let cut = "å\\u{202E}…".as_bytes();
    let length = cut.len();
    assert_eq!(shown, RawShown { kind: 2, length });
    assert_eq!(&out[..length], cut);

    assert_eq!(show(name, &mut out[..2]), NOTHING);
}

#[test]
fn a_null_pointer_or_an_impossible_length_shows_nothing() {
    let name = [b'a'; 4];
    let mut out = [7; 4];
    let null = core::ptr::null();
    let too_long = isize::MAX as usize + 1;
    // SAFETY: the function must return before it uses the bad argument.
    unsafe {
        assert_eq!(logic_show_name(null, 4, out.as_mut_ptr(), 4), NOTHING);
        assert_eq!(
            logic_show_name(name.as_ptr(), 4, core::ptr::null_mut(), 4),
            NOTHING
        );
        assert_eq!(
            logic_show_name(name.as_ptr(), too_long, out.as_mut_ptr(), 4),
            NOTHING
        );
        assert_eq!(
            logic_show_name(name.as_ptr(), 4, out.as_mut_ptr(), too_long),
            NOTHING
        );
    }
    assert_eq!(out, [7; 4]);
}
