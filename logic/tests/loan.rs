//! Tries every sequence of up to six events against the rules.
//!
//! Random timing misses mistakes in the order of events (see the plan's
//! "Genode-prov"), so nothing is left to chance here.

use logic::loan::{Action, Event, Loan};

const LENGTH: usize = 6;

/// What the test itself knows, worked out from the events and actions only.
#[derive(Clone, Default)]
struct Seen {
    asked: Vec<u32>, // every number the picker was opened with
    lent: Vec<u32>,  // every number that led to a loan
    has_file: bool,
    picker_open: bool,
    notified: bool,
}

impl Seen {
    fn note(&mut self, action: Action) {
        match action {
            Action::OpenPicker(number) => {
                self.asked.push(number);
                self.picker_open = true;
            }
            Action::ClosePicker | Action::Refuse => self.picker_open = false,
            Action::Lend => {
                self.lent
                    .push(*self.asked.last().expect("lent without a request"));
                self.has_file = true;
                self.picker_open = false;
            }
            Action::Notify => self.notified = true,
            Action::Free => {
                self.has_file = false;
                self.notified = false;
            }
            Action::Nothing => {}
        }
    }
}

/// Every event that makes sense to try, with the current and the previous number.
fn events(seen: &Seen) -> Vec<Event> {
    let now = seen.asked.last().copied().unwrap_or(0);
    let mut events = vec![Event::Ask, Event::TakeBack, Event::ViewerGone];
    for number in [now, now.wrapping_sub(1)] {
        events.extend([
            Event::Confirm(number),
            Event::Decline(number),
            Event::TimeUp(number),
        ]);
    }
    events
}

/// Calls `check(before, event, action, after)` for every step of every sequence.
fn every_step(check: &mut dyn FnMut(&Seen, Event, Action, &Seen)) {
    fn walk(
        loan: Loan,
        seen: &Seen,
        left: usize,
        check: &mut dyn FnMut(&Seen, Event, Action, &Seen),
    ) {
        if left == 0 {
            return;
        }
        for event in events(seen) {
            let mut next = loan;
            let mut after = seen.clone();
            let action = next.step(event);
            after.note(action);
            check(seen, event, action, &after);
            walk(next, &after, left - 1, check);
        }
    }
    walk(Loan::default(), &Seen::default(), LENGTH, check);
}

#[test]
fn every_sequence_is_tried() {
    let mut steps = 0_usize;
    let mut loans = 0_usize;
    every_step(&mut |_, _, action, _| {
        steps += 1;
        loans += usize::from(action == Action::Lend);
    });
    assert_eq!(steps, (1..=6).map(|n| 9_usize.pow(n)).sum());
    assert!(
        loans > 1000,
        "only {loans} loans, so the rules are hardly tested"
    );
}

#[test]
fn r4_only_the_users_confirmation_lends() {
    every_step(&mut |before, event, action, _| {
        let current = before.picker_open.then(|| before.asked.last().unwrap());
        let confirmed = matches!(event, Event::Confirm(n) if Some(&n) == current);
        assert_eq!(
            action == Action::Lend,
            confirmed,
            "{event:?} gave {action:?}"
        );
    });
}

#[test]
fn r10_the_file_is_freed_when_the_time_is_up() {
    every_step(&mut |before, event, action, after| {
        let now = before.asked.last().copied();
        if before.has_file && !before.notified && event == Event::TakeBack {
            assert_eq!(action, Action::Notify);
        }
        if before.notified {
            // Nothing the viewer does can delay it. Only two things free the file.
            let frees =
                event == Event::ViewerGone || matches!(event, Event::TimeUp(n) if Some(n) == now);
            assert_eq!(action == Action::Free, frees, "{event:?} gave {action:?}");
            assert_eq!(after.has_file, !frees);
        }
    });
}

#[test]
fn r11_nothing_is_lent_after_the_viewer_is_gone() {
    every_step(&mut |before, event, action, after| {
        if event == Event::ViewerGone {
            assert!(!after.has_file && !after.picker_open);
            assert_eq!(action == Action::Free, before.has_file);
            assert_eq!(action == Action::ClosePicker, before.picker_open);
        }
    });
}

#[test]
fn r13_one_request_at_a_time() {
    every_step(&mut |before, event, action, _| {
        if event == Event::Ask {
            let busy = before.picker_open || before.has_file;
            assert_eq!(action == Action::Nothing, busy);
        }
    });
}

#[test]
fn r14_a_no_or_a_failure_gives_no_right() {
    every_step(&mut |before, event, action, after| {
        if let Event::Decline(number) = event {
            assert_eq!(after.has_file, before.has_file);
            let current = before.picker_open && before.asked.last() == Some(&number);
            assert_eq!(action == Action::Refuse, current);
        }
    });
}

#[test]
fn r16_an_approval_works_once() {
    every_step(&mut |_, _, _, after| {
        let mut unique = after.lent.clone();
        unique.dedup();
        assert_eq!(unique, after.lent);
        assert!(after.asked.windows(2).all(|pair| pair[0] < pair[1]));
    });
}

#[test]
fn r16_numbers_never_start_over() {
    let mut loan = Loan::from_raw(0, u32::MAX - 1).unwrap();
    assert_eq!(loan.step(Event::Ask), Action::OpenPicker(u32::MAX));
    assert_eq!(loan.step(Event::Decline(u32::MAX)), Action::Refuse);
    assert_eq!(loan.step(Event::Ask), Action::Refuse);
    assert_eq!(loan.step(Event::Confirm(0)), Action::Nothing);
}

#[test]
fn r14_an_ended_loan_grants_nothing_more() {
    let mut loan = Loan::ENDED;
    for event in [Event::Confirm(u32::MAX), Event::Confirm(0), Event::TakeBack] {
        assert_eq!(loan.step(event), Action::Nothing);
    }
    assert_eq!(loan.step(Event::Ask), Action::Refuse);
}

#[test]
fn raw_values_survive_a_round_trip() {
    let mut loan = Loan::default();
    let mut stages = vec![loan.to_raw().0];
    for event in [Event::Ask, Event::Confirm(1), Event::TakeBack] {
        loan.step(event);
        let (stage, request) = loan.to_raw();
        assert_eq!(request, 1);
        assert_eq!(Loan::from_raw(stage, request), Some(loan));
        stages.push(stage);
    }
    assert_eq!(stages, [0, 1, 2, 3]);
    assert_eq!(Loan::from_raw(4, 1), None);
    assert_eq!(Loan::from_raw(u32::MAX, 1), None);
}
