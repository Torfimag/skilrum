//! Decides when a file is lent to a viewer and when it is taken back.
//!
//! One request and one file at a time. This module only decides. The C++ shell
//! carries the decision out: it opens the file picker, hands out the copy, keeps
//! the time and frees the copy.
//!
//! Anything unexpected, such as an answer to an old request, changes nothing and
//! gives no right.
//!
//! What happens when the user takes a file back:
//!
//! 1. The viewer is told, and the clock is started: [`Action::Notify`].
//! 2. When [`TIME_TO_LET_GO_MS`] is over the copy is freed, whatever the viewer
//!    is doing: [`Action::Free`]. The same happens at once if the viewer is gone,
//!    or if the user clicks again. The latter also helps if the clock never rings.
//! 3. The shell says when the memory is gone: [`Event::Freed`]. Not until then is
//!    the user told so, and not until then can a new file be asked for.
//!
//! If step 3 never comes, the user is never told that the file is gone, and
//! nothing more is lent.

/// How long a viewer may keep a file that has been taken back. Rule R10 allows
/// one second at most.
pub const TIME_TO_LET_GO_MS: u32 = 500;
const _: () = assert!(TIME_TO_LET_GO_MS <= 1000);

/// Which viewer, and which request, an event or an action is about.
///
/// The shell gives every viewer that connects a new number, from 1 and up. A
/// viewer that is started again is a new viewer. A viewer never says its own
/// number. Requests are numbered here, also from 1. Since no number is used
/// twice, something said about an old one cannot match a new one.
#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug, Default)]
pub struct Id {
    pub viewer: u32,
    pub request: u32,
}

/// What has happened.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Event {
    /// A viewer asks for a file. It cannot say which one.
    Ask { viewer: u32 },
    /// The user has confirmed a file in the picker, and the copy is ready.
    Confirm(Id),
    /// The user said no, or something failed before the file was lent.
    Decline(Id),
    /// The user takes back the file that was lent for this request.
    TakeBack(Id),
    /// The time the viewer has to let go is over.
    TimeUp(Id),
    /// The copy is freed and every session that led to it is closed.
    Freed(Id),
    /// A viewer has stopped, or has been started again.
    ViewerGone { viewer: u32 },
}

/// What the shell must do now, and for whom.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Action {
    Nothing,
    OpenPicker(Id),
    ClosePicker(Id),
    /// Give the copy to this viewer, and to no other.
    Lend(Id),
    /// Tell this viewer "not granted", without a reason. The request is 0 if it
    /// never got a number. Something else may then be going on, for this viewer
    /// or for another one, and is not changed.
    Refuse(Id),
    /// Tell the viewer "taken back", and start the clock for `TimeUp`.
    Notify(Id),
    /// Free the copy, whatever the viewer is doing, and answer with `Freed`.
    Free(Id),
    /// Tell the user that the file is no longer lent.
    ShowRemoved(Id),
}

#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug, Default)]
enum Stage {
    /// Nothing is lent and nobody has asked.
    #[default]
    Idle,
    /// The picker is open.
    Asked,
    /// The viewer has the file.
    Lent,
    /// The viewer has the file and has been told to let go.
    Closing,
    /// The shell has been told to free the copy, but has not said that it is done.
    Freeing,
}

#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug, Default)]
pub struct Loan {
    stage: Stage,
    /// The viewer that is being served, or 0 when idle, and the latest request.
    now: Id,
}

impl Loan {
    /// Nothing is lent, and there are no numbers left for new requests.
    pub const ENDED: Self = Self {
        stage: Stage::Idle,
        now: Id {
            viewer: 0,
            request: u32::MAX,
        },
    };

    pub fn step(&mut self, event: Event) -> Action {
        let now = self.now;
        let (stage, action) = match (self.stage, event) {
            (Stage::Idle, Event::Ask { viewer }) => match now.request.checked_add(1) {
                Some(request) if viewer != 0 => {
                    let next = Id { viewer, request };
                    self.now = next;
                    (Stage::Asked, Action::OpenPicker(next))
                }
                _ => (Stage::Idle, refuse(viewer)),
            },
            (stage, Event::Ask { viewer }) => (stage, refuse(viewer)),

            (Stage::Asked, Event::Confirm(id)) if id == now => (Stage::Lent, Action::Lend(now)),
            (Stage::Asked, Event::Decline(id)) if id == now => (Stage::Idle, Action::Refuse(now)),
            (Stage::Asked, Event::ViewerGone { viewer }) if viewer == now.viewer => {
                (Stage::Idle, Action::ClosePicker(now))
            }

            (Stage::Lent, Event::TakeBack(id)) if id == now => {
                (Stage::Closing, Action::Notify(now))
            }
            (Stage::Closing, Event::TimeUp(id) | Event::TakeBack(id)) if id == now => {
                (Stage::Freeing, Action::Free(now))
            }
            (Stage::Lent | Stage::Closing, Event::ViewerGone { viewer })
                if viewer == now.viewer =>
            {
                (Stage::Freeing, Action::Free(now))
            }
            (Stage::Freeing, Event::Freed(id)) if id == now => {
                (Stage::Idle, Action::ShowRemoved(now))
            }

            (stage, _) => (stage, Action::Nothing),
        };
        self.stage = stage;
        if stage == Stage::Idle {
            self.now.viewer = 0;
        }
        action
    }

    /// The state as plain numbers, for the C++ shell to keep.
    pub fn to_raw(self) -> (u32, Id) {
        let stage = match self.stage {
            Stage::Idle => 0,
            Stage::Asked => 1,
            Stage::Lent => 2,
            Stage::Closing => 3,
            Stage::Freeing => 4,
        };
        (stage, self.now)
    }

    /// `None` if the numbers are not such that `to_raw` can give them.
    ///
    /// This finds a state that cannot be right. It cannot find one that has been
    /// changed into another possible state, so the shell must never change it.
    pub fn from_raw(stage: u32, now: Id) -> Option<Self> {
        let stage = match stage {
            0 => Stage::Idle,
            1 => Stage::Asked,
            2 => Stage::Lent,
            3 => Stage::Closing,
            4 => Stage::Freeing,
            _ => return None,
        };
        let possible = if stage == Stage::Idle {
            now.viewer == 0
        } else {
            now.viewer != 0 && now.request != 0
        };
        possible.then_some(Self { stage, now })
    }
}

/// A no to a request that never got a number.
fn refuse(viewer: u32) -> Action {
    Action::Refuse(Id { viewer, request: 0 })
}
