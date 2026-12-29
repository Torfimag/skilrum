//! Tries every sequence of up to nine events against the rules.
//!
//! Random timing misses mistakes in the order of events (see the plan's
//! "Genode-prov"), so nothing is left to chance here.
//!
//! There are two viewers. The second one is the first one started again: it can
//! be there before the shell has said that the first one is gone.
//!
//! `Seen` is what a bystander would see: is there a picker on the screen, is there
//! a copy in memory, does the viewer have it? It is worked out from what the shell
//! is told and says, never from the logic's own state.

use logic::loan::{Action, Event, Id, Loan, TIME_TO_LET_GO_MS};
use std::collections::HashMap;

const LENGTH: u32 = 9;
const EVENTS: usize = 25;

#[derive(Clone, Default, PartialEq, Eq, Hash)]
struct Seen {
    asked: Vec<Id>,  // every request the picker was opened for
    lent: Vec<Id>,   // every request that led to a loan
    picker: bool,    // the picker is on the screen
    withdrawn: bool, // and has been told to close
    copy: bool,      // there is a copy, whole or not
    copying: bool,   // and the shell is still making it
    has_file: bool,  // the viewer has it
    notified: bool,  // and has been told to let go
}

impl Seen {
    /// The latest request, which is the only one that can still matter.
    fn now(&self) -> Option<Id> {
        self.asked.last().copied()
    }

    fn is_now(&self, id: Id) -> bool {
        self.now() == Some(id)
    }

    /// The shell has been told to free the copy, but has not said that it is done.
    fn freeing(&self) -> bool {
        self.copy && !self.copying && !self.has_file
    }

    /// What the shell says has happened, whatever the logic makes of it.
    fn hear(&mut self, event: Event) {
        match event {
            Event::Confirm(id) | Event::Decline(id) if self.is_now(id) => {
                self.picker = false;
                self.withdrawn = false;
            }
            Event::CopyFailed(id) if self.is_now(id) && self.copying => {
                self.copy = false;
                self.copying = false;
            }
            Event::Freed(id) if self.is_now(id) && self.freeing() => self.copy = false,
            _ => {}
        }
    }

    /// What the shell does because the logic says so.
    fn obey(&mut self, action: Action) {
        match action {
            Action::OpenPicker(id) => {
                self.asked.push(id);
                self.picker = true;
            }
            Action::ClosePicker(_) => self.withdrawn = true,
            Action::Copy(_) => {
                self.copy = true;
                self.copying = true;
            }
            Action::Lend(id) => {
                self.lent.push(id);
                self.copying = false;
                self.has_file = true;
            }
            Action::Notify(_) => self.notified = true,
            Action::Free(_) => {
                self.copying = false;
                self.has_file = false;
                self.notified = false;
            }
            Action::Refuse(_) | Action::ShowRemoved(_) | Action::Nothing => {}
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
    /// The logic's state after the step.
    then: Loan,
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
            Event::Copied(id),
            Event::CopyFailed(id),
            Event::TakeBack(id),
            Event::TimeUp(id),
            Event::Freed(id),
        ]);
    }
    assert_eq!(events.len(), EVENTS);
    events
}

/// Calls `check` for every step of every sequence.
///
/// Two sequences that end in the same place, for the logic and for the test, can
/// only go on in the same way. They are therefore continued together. That makes
/// four million million sequences quick to try, and leaves none out.
fn every_step(mut check: impl FnMut(Step)) {
    let mut places = HashMap::from([((Loan::default(), Seen::default()), 1)]);
    for _ in 0..LENGTH {
        let mut next = HashMap::new();
        for ((loan, before), sequences) in places {
            for event in events(&before) {
                let mut then = loan;
                let action = then.step(event);
                let mut after = before.clone();
                after.hear(event);
                after.obey(action);
                check(Step {
                    before: &before,
                    event,
                    action,
                    after: &after,
                    unchanged: then == loan,
                    then,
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
    let mut kinds = HashMap::new();
    every_step(|step| {
        steps += step.sequences;
        *kinds
            .entry(std::mem::discriminant(&step.action))
            .or_insert(0) += step.sequences;
    });
    let expected: u64 = (1..=LENGTH).map(|n| (EVENTS as u64).pow(n)).sum();
    assert_eq!(steps, expected);
    assert_eq!(kinds.len(), 9, "an action was never seen");
    assert!(kinds.values().all(|times| *times > 1000), "{kinds:?}");
}

#[test]
fn r4_only_the_users_confirmation_leads_to_a_copy() {
    every_step(|step| {
        let confirmed = step.before.picker
            && !step.before.withdrawn
            && matches!(step.event, Event::Confirm(id) if step.before.is_now(id));
        let copies = matches!(step.action, Action::Copy(_));
        assert_eq!(copies, confirmed, "{:?}", step.event);
    });
}

#[test]
fn r4_only_a_finished_copy_is_lent() {
    every_step(|step| {
        let ready = step.before.copying
            && matches!(step.event, Event::Copied(id) if step.before.is_now(id));
        let lends = matches!(step.action, Action::Lend(_));
        assert_eq!(lends, ready, "{:?}", step.event);
    });
}

/// The shell never has to remember a number of its own, and cannot start the
/// clock for one request and stop it for another.
#[test]
fn r10_every_answer_says_what_it_is_about() {
    every_step(|step| match step.action {
        // The one silent change: nobody is left to tell that the picker is gone.
        Action::Nothing => assert!(step.unchanged || step.before.withdrawn),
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
        | Action::Copy(id)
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
            let right = step.before.has_file && step.before.is_now(id);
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
        let done = step.before.freeing()
            && matches!(step.event, Event::Freed(id) if step.before.is_now(id));
        let shown = matches!(step.action, Action::ShowRemoved(_));
        assert_eq!(shown, done, "{:?}", step.event);
        if step.before.freeing() && !done {
            assert!(step.unchanged, "{:?}", step.event);
        }
    });
}

/// Nothing that the logic asked for may be forgotten: neither a picker on the
/// screen nor a copy in memory.
#[test]
fn r14_a_new_request_waits_until_everything_from_the_old_one_is_gone() {
    every_step(|step| {
        if let Event::Ask { viewer } = step.event {
            let clean = !step.before.picker && !step.before.copy;
            assert_eq!(matches!(step.action, Action::OpenPicker(_)), clean);
            if !clean {
                let refused = Action::Refuse(Id { viewer, request: 0 });
                assert_eq!(step.action, refused);
            }
        }
    });
}

/// Wherever it is, the logic gets back to the start when the shell says that the
/// viewer, the picker and the copy are gone. It can wait, but never get stuck.
#[test]
fn r14_every_request_can_be_ended() {
    every_step(|step| {
        let (mut loan, mut seen) = (step.then, step.after.clone());
        let Some(now) = seen.now() else { return };
        for event in [
            Event::ViewerGone { viewer: now.viewer },
            Event::Decline(now),
            Event::Freed(now),
        ] {
            let action = loan.step(event);
            seen.hear(event);
            seen.obey(action);
        }
        assert!(!seen.picker && !seen.copy);
        let next = loan.step(Event::Ask { viewer: 2 });
        assert!(matches!(next, Action::OpenPicker(_)), "{next:?}");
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
                assert!(!step.after.has_file && !step.after.copying);
                assert_eq!(step.after.picker, step.after.withdrawn);
            } else {
                assert!(step.unchanged && step.action == Action::Nothing);
            }
        }
    });
}

#[test]
fn r13_one_request_at_a_time() {
    every_step(|step| {
        if let Action::OpenPicker(_) = step.action {
            assert!(!step.before.has_file && !step.before.copying && !step.before.picker);
        }
    });
}

#[test]
fn r14_a_no_or_a_failure_gives_no_right() {
    every_step(|step| {
        let (id, expected) = match step.event {
            Event::Decline(id) => (id, step.before.picker && !step.before.withdrawn),
            Event::CopyFailed(id) => (id, step.before.copying),
            _ => return,
        };
        assert_eq!(step.after.has_file, step.before.has_file);
        let told = step.before.is_now(id) && expected;
        assert_eq!(matches!(step.action, Action::Refuse(_)), told);
    });
}

#[test]
fn r14_what_is_about_another_request_changes_nothing() {
    every_step(|step| {
        let (Event::Confirm(id)
        | Event::Decline(id)
        | Event::Copied(id)
        | Event::CopyFailed(id)
        | Event::TakeBack(id)
        | Event::TimeUp(id)
        | Event::Freed(id)) = step.event
        else {
            return;
        };
        if !step.before.is_now(id) {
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

    let id = Id {
        viewer: 1,
        request: 1,
    };
    let refused = Id {
        viewer: 2,
        request: 0,
    };
    let mut loan = Loan::default();
    for (event, action) in [
        (Event::Ask { viewer: 1 }, Action::OpenPicker(id)),
        (Event::Ask { viewer: 2 }, Action::Refuse(refused)),
        (Event::Confirm(id), Action::Copy(id)),
        (Event::Copied(id), Action::Lend(id)), // not to viewer 2
        (Event::ViewerGone { viewer: 1 }, Action::Free(id)),
        (Event::Freed(id), Action::ShowRemoved(id)),
    ] {
        assert_eq!(loan.step(event), action);
    }
}

/// The user clicks yes just as the viewer disappears. The answer comes too late:
/// it says that the picker is closed, and nothing else.
#[test]
fn r16_a_late_yes_gives_no_copy_and_no_second_picker() {
    let old = Id {
        viewer: 1,
        request: 1,
    };
    let new = Id {
        viewer: 2,
        request: 2,
    };
    let refused = Id { request: 0, ..new };
    let mut loan = Loan::default();
    for (event, action) in [
        (Event::Ask { viewer: 1 }, Action::OpenPicker(old)),
        (Event::ViewerGone { viewer: 1 }, Action::ClosePicker(old)),
        (Event::Ask { viewer: 2 }, Action::Refuse(refused)), // still on the screen
        (Event::Confirm(old), Action::Nothing),
        (Event::Ask { viewer: 2 }, Action::OpenPicker(new)),
        (Event::Confirm(old), Action::Nothing),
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
            for event in [Event::Confirm(id), Event::Copied(id), Event::Freed(id)] {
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
    let after = |events: &[Event]| {
        let mut loan = Loan::default();
        for event in events {
            loan.step(*event);
        }
        loan
    };
    let ask = Event::Ask { viewer: 7 };
    let (yes, copied, click) = (Event::Confirm(id), Event::Copied(id), Event::TakeBack(id));
    for (stage, events) in [
        (1, &[ask][..]),
        (2, &[ask, Event::ViewerGone { viewer: 7 }]),
        (3, &[ask, yes]),
        (4, &[ask, yes, copied]),
        (5, &[ask, yes, copied, click]),
        (6, &[ask, yes, copied, click, click]),
    ] {
        let loan = after(events);
        assert_eq!(loan.to_raw(), (stage, id));
        assert_eq!(Loan::from_raw(stage, id), Some(loan));
    }
    assert_eq!(Loan::default().to_raw(), (0, Id::default()));
    let ended = after(&[ask, Event::Decline(id)]);
    assert_eq!(ended.to_raw(), (0, Id { viewer: 0, ..id }));
}

/// Only what `to_raw` can give is accepted.
#[test]
fn r14_an_impossible_state_is_not_accepted() {
    for stage in [0, 1, 2, 3, 4, 5, 6, 7, u32::MAX] {
        for viewer in [0, 1, u32::MAX] {
            for request in [0, 1, u32::MAX] {
                let possible = match stage {
                    0 => viewer == 0,
                    1..=6 => viewer != 0 && request != 0,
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
