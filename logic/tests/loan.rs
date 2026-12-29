//! Tries every sequence of up to six events against the rules.
//!
//! Random timing misses mistakes in the order of events (see the plan's
//! "Genode-prov"), so nothing is left to chance here.
//!
//! There are two viewers. The second one is the first one started again: it can
//! be there before the shell has said that the first one is gone.

use logic::loan::{Action, Event, Id, Loan, TIME_TO_LET_GO_MS};
use std::collections::HashMap;

const LENGTH: u32 = 6;

/// What the test itself knows, worked out from the events and actions only.
#[derive(Clone, Default, PartialEq, Eq, Hash)]
struct Seen {
    asked: Vec<Id>, // every request the picker was opened for
    lent: Vec<Id>,  // every request that led to a loan
    has_file: bool,
    picker_open: bool,
    notified: bool,
    freeing: bool, // told to free the copy, but it has not been done yet
}

impl Seen {
    /// The latest request, which is the only one that can still matter.
    fn now(&self) -> Option<Id> {
        self.asked.last().copied()
    }

    fn busy(&self) -> bool {
        self.picker_open || self.has_file || self.freeing
    }

    fn note(&mut self, action: Action) {
        match action {
            Action::OpenPicker(id) => {
                self.asked.push(id);
                self.picker_open = true;
            }
            Action::Lend(id) => {
                self.lent.push(id);
                self.has_file = true;
                self.picker_open = false;
            }
            Action::Notify(_) => self.notified = true,
            Action::Free(_) => {
                self.has_file = false;
                self.notified = false;
                self.freeing = true;
            }
            Action::ShowRemoved(_) => self.freeing = false,
            Action::ClosePicker(_) => self.picker_open = false,
            Action::Refuse(id) if id.request != 0 => self.picker_open = false,
            Action::Refuse(_) | Action::Nothing => {}
        }
    }
}

/// One step, seen from the outside.
struct Step<'a> {
    before: &'a Seen,
    event: Event,
    action: Action,
    after: &'a Seen,
    /// The logic's own state is the same as before.
    unchanged: bool,
    /// How many of the sequences come here.
    sequences: u64,
}

/// What both viewers can do, and what can be said about the latest request, about
/// the same request but the other viewer, and about the request before it.
fn events(seen: &Seen) -> Vec<Event> {
    let now = seen.now().unwrap_or(Id {
        viewer: 1,
        request: 0,
    });
    let other_viewer = Id {
        viewer: 3 - now.viewer,
        ..now
    };
    let old_request = Id {
        request: now.request.wrapping_sub(1),
        ..now
    };
    let mut events = Vec::new();
    for viewer in [1, 2] {
        events.extend([Event::Ask { viewer }, Event::ViewerGone { viewer }]);
    }
    for id in [now, other_viewer, old_request] {
        events.extend([
            Event::Confirm(id),
            Event::Decline(id),
            Event::TakeBack(id),
            Event::TimeUp(id),
            Event::Freed(id),
        ]);
    }
    events
}

/// Calls `check` for every step of every sequence.
///
/// Two sequences that end in the same place, for the logic and for the test, can
/// only go on in the same way. They are therefore continued together. That makes
/// 47 million sequences quick to try, and leaves none out.
fn every_step(mut check: impl FnMut(Step)) {
    let mut places = HashMap::from([((Loan::default(), Seen::default()), 1)]);
    for _ in 0..LENGTH {
        let mut next = HashMap::new();
        for ((loan, before), sequences) in places {
            for event in events(&before) {
                let mut then = loan;
                let action = then.step(event);
                let mut after = before.clone();
                after.note(action);
                check(Step {
                    before: &before,
                    event,
                    action,
                    after: &after,
                    unchanged: then == loan,
                    sequences,
                });
                *next.entry((then, after)).or_insert(0) += sequences;
            }
        }
        places = next;
    }
}

#[test]
fn every_sequence_is_tried() {
    let mut steps = 0;
    let mut loans = 0;
    let mut removed = 0;
    every_step(|step| {
        steps += step.sequences;
        match step.action {
            Action::Lend(_) => loans += step.sequences,
            Action::ShowRemoved(_) => removed += step.sequences,
            _ => {}
        }
    });
    assert_eq!(steps, (1..=LENGTH).map(|n| 19_u64.pow(n)).sum());
    assert!(
        loans > 1000 && removed > 1000,
        "{loans} loans, {removed} removed"
    );
}

#[test]
fn r4_only_the_users_confirmation_lends() {
    every_step(|step| {
        let confirmed = step.before.picker_open
            && matches!(step.event, Event::Confirm(id) if Some(id) == step.before.now());
        let lends = matches!(step.action, Action::Lend(_));
        assert_eq!(lends, confirmed, "{:?}", step.event);
    });
}

/// The shell never has to remember a number of its own, and cannot start the
/// clock for one request and stop it for another.
#[test]
fn r10_every_answer_says_what_it_is_about() {
    every_step(|step| match step.action {
        Action::Nothing => assert!(step.unchanged),
        Action::OpenPicker(id) => {
            assert_eq!(step.event, Event::Ask { viewer: id.viewer });
            assert_eq!(step.after.now(), Some(id));
        }
        // Zero because a request that never got a number was refused.
        Action::Refuse(id) if id.request == 0 => {
            assert_eq!(step.event, Event::Ask { viewer: id.viewer });
            assert!(step.unchanged);
        }
        Action::ClosePicker(id)
        | Action::Lend(id)
        | Action::Refuse(id)
        | Action::Notify(id)
        | Action::Free(id)
        | Action::ShowRemoved(id) => assert_eq!(step.before.now(), Some(id)),
    });
}

#[test]
fn r10_the_user_takes_back_the_file_that_was_clicked() {
    every_step(|step| {
        if let Event::TakeBack(id) = step.event {
            let right = step.before.has_file && step.before.now() == Some(id);
            let expected = match (right, step.before.notified) {
                (false, _) => Action::Nothing, // a late click, meant for another file
                (true, false) => Action::Notify(id),
                (true, true) => Action::Free(id), // clicked again: do not wait
            };
            assert_eq!(step.action, expected);
        }
    });
}

#[test]
fn r10_the_file_is_freed_whatever_the_viewer_does() {
    every_step(|step| {
        let Some(now) = step.before.now().filter(|_| step.before.has_file) else {
            assert!(!matches!(step.action, Action::Free(_)));
            return;
        };
        let gone = Event::ViewerGone { viewer: now.viewer };
        let over = [Event::TimeUp(now), Event::TakeBack(now)].contains(&step.event);
        let frees = step.event == gone || step.before.notified && over;
        assert_eq!(step.action == Action::Free(now), frees, "{:?}", step.event);
        assert_eq!(step.after.has_file, !frees);
    });
}

#[test]
fn r10_removed_is_shown_only_when_the_memory_is_gone() {
    every_step(|step| {
        let done = step.before.freeing
            && matches!(step.event, Event::Freed(id) if Some(id) == step.before.now());
        let shown = matches!(step.action, Action::ShowRemoved(_));
        assert_eq!(shown, done, "{:?}", step.event);
        if step.before.freeing && !done {
            assert!(step.unchanged, "{:?}", step.event);
        }
    });
}

#[test]
fn r10_the_viewer_has_at_most_one_second() {
    assert!((1..=1000).contains(&TIME_TO_LET_GO_MS));
}

#[test]
fn r11_nothing_is_lent_after_the_viewer_is_gone() {
    every_step(|step| {
        if let Event::ViewerGone { viewer } = step.event {
            let its_own = step.before.now().is_some_and(|id| id.viewer == viewer);
            if its_own {
                assert!(!step.after.has_file && !step.after.picker_open);
            } else {
                assert!(step.unchanged && step.action == Action::Nothing);
            }
        }
    });
}

#[test]
fn r13_one_request_at_a_time() {
    every_step(|step| {
        if let Event::Ask { viewer } = step.event {
            let refused = Action::Refuse(Id { viewer, request: 0 });
            assert_eq!(step.action == refused, step.before.busy());
        }
    });
}

#[test]
fn r14_a_no_or_a_failure_gives_no_right() {
    every_step(|step| {
        if let Event::Decline(id) = step.event {
            assert_eq!(step.after.has_file, step.before.has_file);
            let current = step.before.picker_open && step.before.now() == Some(id);
            assert_eq!(matches!(step.action, Action::Refuse(_)), current);
        }
    });
}

#[test]
fn r14_what_is_about_another_request_changes_nothing() {
    every_step(|step| {
        let (Event::Confirm(id)
        | Event::Decline(id)
        | Event::TakeBack(id)
        | Event::TimeUp(id)
        | Event::Freed(id)) = step.event
        else {
            return;
        };
        if step.before.now() != Some(id) {
            assert_eq!(step.action, Action::Nothing, "{:?}", step.event);
            assert!(step.unchanged, "{:?}", step.event);
        }
    });
}

#[test]
fn r16_an_approval_works_once() {
    every_step(|step| {
        let mut unique = step.after.lent.clone();
        unique.dedup();
        assert_eq!(unique, step.after.lent);
        let numbers = step.after.asked.windows(2);
        assert!(
            numbers
                .clone()
                .all(|pair| pair[0].request < pair[1].request)
        );
    });
}

/// The viewer that asked is the only one that can get the file, even if it has
/// been started again and the shell has not said so yet.
#[test]
fn r16_an_approval_is_for_the_viewer_that_asked() {
    every_step(|step| {
        if let Action::Lend(id) = step.action {
            assert!(step.before.asked.contains(&id));
        }
    });

    let [first, again] = [1, 2];
    let id = Id {
        viewer: first,
        request: 1,
    };
    let refused = Id {
        viewer: again,
        request: 0,
    };
    let mut loan = Loan::default();
    for (event, action) in [
        (Event::Ask { viewer: first }, Action::OpenPicker(id)),
        (Event::Ask { viewer: again }, Action::Refuse(refused)),
        (Event::Confirm(id), Action::Lend(id)), // not to `again`
        (Event::ViewerGone { viewer: first }, Action::Free(id)),
        (Event::Freed(id), Action::ShowRemoved(id)),
    ] {
        assert_eq!(loan.step(event), action);
    }
}

#[test]
fn r16_numbers_never_start_over() {
    let none = Id::default();
    let last = Id {
        viewer: 1,
        request: u32::MAX,
    };
    let refused = Action::Refuse(Id { request: 0, ..last });
    let mut loan = Loan::from_raw(
        0,
        Id {
            request: u32::MAX - 1,
            ..none
        },
    )
    .unwrap();
    assert_eq!(
        loan.step(Event::Ask { viewer: 1 }),
        Action::OpenPicker(last)
    );
    assert_eq!(loan.step(Event::Decline(last)), Action::Refuse(last));
    assert_eq!(loan.step(Event::Ask { viewer: 1 }), refused);
    assert_eq!(loan, Loan::ENDED);
}

#[test]
fn r14_an_ended_loan_grants_nothing_more() {
    let mut loan = Loan::ENDED;
    for viewer in [0, 1] {
        for request in [0, 1, u32::MAX] {
            let id = Id { viewer, request };
            for event in [Event::Confirm(id), Event::TakeBack(id), Event::Freed(id)] {
                assert_eq!(loan.step(event), Action::Nothing);
            }
        }
        let refused = Id { viewer, request: 0 };
        assert_eq!(loan.step(Event::Ask { viewer }), Action::Refuse(refused));
    }
    assert_eq!(loan, Loan::ENDED);
}

/// Zero means "no viewer", so nobody can be lent a file under that number.
#[test]
fn r14_a_viewer_without_a_number_is_refused() {
    let mut loan = Loan::default();
    let refused = Action::Refuse(Id::default());
    assert_eq!(loan.step(Event::Ask { viewer: 0 }), refused);
    assert_eq!(loan, Loan::default());
}

#[test]
fn raw_values_survive_a_round_trip() {
    let id = Id {
        viewer: 7,
        request: 1,
    };
    let mut loan = Loan::default();
    let mut stages = vec![loan.to_raw().0];
    for event in [
        Event::Ask { viewer: 7 },
        Event::Confirm(id),
        Event::TakeBack(id),
        Event::TimeUp(id),
    ] {
        loan.step(event);
        let (stage, raw_id) = loan.to_raw();
        assert_eq!(raw_id, id);
        assert_eq!(Loan::from_raw(stage, raw_id), Some(loan));
        stages.push(stage);
    }
    assert_eq!(stages, [0, 1, 2, 3, 4]);
    loan.step(Event::Freed(id));
    assert_eq!(loan.to_raw(), (0, Id { viewer: 0, ..id }));
}

/// Only what `to_raw` can give is accepted.
#[test]
fn r14_an_impossible_state_is_not_accepted() {
    for stage in [0, 1, 2, 3, 4, 5, u32::MAX] {
        for viewer in [0, 1, u32::MAX] {
            for request in [0, 1, u32::MAX] {
                let possible = match stage {
                    0 => viewer == 0,
                    1..=4 => viewer != 0 && request != 0,
                    _ => false,
                };
                let id = Id { viewer, request };
                let loan = Loan::from_raw(stage, id);
                assert_eq!(loan.is_some(), possible, "stage {stage}, {id:?}");
                assert!(loan.is_none_or(|loan| loan.to_raw() == (stage, id)));
            }
        }
    }
}
