//! Decides when a file is lent to a viewer and when it is taken back.
//!
//! One request and one file at a time. This module only decides. The C++ shell
//! carries the decision out: it opens the file picker, makes and frees the copy,
//! hands it out and keeps the time.
//!
//! Anything unexpected, such as an answer to an old request, changes nothing and
//! gives no right.
//!
//! # From a request to a loan
//!
//! 1. A viewer asks, and the picker is opened: [`Action::OpenPicker`].
//! 2. The picker closes, with a yes or a no: [`Event::Confirm`], [`Event::Decline`].
//! 3. Not until then is the file copied, and only if the answer still counts:
//!    [`Action::Copy`]. So there is never a copy that the logic does not know of.
//! 4. The copy is lent when it is whole: [`Event::Copied`], [`Action::Lend`].
//!
//! If the viewer disappears while the picker is open, the picker is told to close
//! and the logic waits for its answer. That is always a no, whatever it says. A
//! new picker is not opened before the old one is gone, because a click meant for
//! one viewer must not reach the picker of another.
//!
//! # Taking a file back
//!
//! 1. The viewer is told, and the clock is started: [`Action::Notify`].
//! 2. When [`TIME_TO_LET_GO_MS`] is over the copy is freed, whatever the viewer
//!    is doing: [`Action::Free`]. The same happens at once if the viewer is gone,
//!    or if the user clicks again. The latter also helps if the clock never rings.
//! 3. The shell says when the memory is gone: [`Event::Freed`]. Not until then is
//!    the user told so, and not until then can a new file be asked for.
//!
//! A viewer that still reads when the copy is freed is stopped by the kernel. No
//! one else is affected. What it has already read, it may have saved.
//!
//! # If an answer never comes
//!
//! The logic never goes on because time has passed. If the picker, the copying or
//! the freeing does not answer, it stays where it is: nothing more is lent, and
//! the user is not told that a file is gone when it may not be. The way out is to
//! start the file broker again. The kernel then takes back all its memory, and
//! the new one starts with nothing lent.

/// How long a viewer may keep a file that has been taken back. Rule R10 allows
/// one second at most.
pub const TIME_TO_LET_GO_MS: u32 = 500;
const _: () = assert!(TIME_TO_LET_GO_MS <= 1000);

/// Which viewer, and which request, an event or an action is about.
///
/// The shell gives every viewer that connects a new number, from 1 and up. A
/// viewer that is started again is a new viewer. Requests are numbered here, also
/// from 1. No number is used twice, so something said about an old one cannot
/// match a new one.
///
/// That holds as long as the file broker lives. If it is started again it counts
/// from 1 again. Therefore the numbers must never leave it: not to a viewer, and
/// not to the picker. The shell knows what an answer is about from the capability
/// it came through. It makes a new one for every request and takes it away when
/// the answer has come. All of them die with the broker.
///
/// The picker must be a client of the broker, never the other way round. When a
/// server is started again, Genode's init does the same with its clients, but a
/// server lives on when its client is started again.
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
    /// The picker is closed, and the user chose a file.
    Confirm(Id),
    /// The picker is closed without a file: the user said no, it took too long,
    /// something failed, or it was told to close.
    Decline(Id),
    /// The copy is whole.
    Copied(Id),
    /// There is no copy, and nothing is left of an unfinished one.
    CopyFailed(Id),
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
    /// Open the picker. When it is closed, and not before, answer with `Confirm`
    /// or `Decline`.
    OpenPicker(Id),
    /// Close the picker, and answer with `Decline` when it is closed. A `Confirm`
    /// that was already on its way does just as well.
    ClosePicker(Id),
    /// Copy the file the user chose. Answer with `Copied` or `CopyFailed`.
    ///
    /// The logic does not know which file it is. The shell must see to it that it
    /// is the one the user saw, although some time has passed since then:
    /// - The list is the one that was made when the picker was opened. It is not
    ///   read again, so a row always means the same name.
    /// - Nobody else can write in the folder (rule R6). This is what protects. To
    ///   hold the file open does not: Genode's file server remembers only the
    ///   path, and goes on with whatever has that name now.
    /// - If the size or the time of change is not the same as in the list, or has
    ///   changed when the copy is made, the answer is `CopyFailed`. That finds an
    ///   accident, but not somebody who can write, and so can set the time.
    Copy(Id),
    /// Give the copy to this viewer, and to no other.
    Lend(Id),
    /// Tell this viewer "not granted", without a reason. The request is 0 if it
    /// never got a number. Something else may then be going on, for this viewer
    /// or for another one, and is not changed.
    Refuse(Id),
    /// Tell the viewer "taken back", and start the clock for `TimeUp`.
    Notify(Id),
    /// Free the copy, whole or not, whatever the viewer is doing. Answer with
    /// `Freed`.
    Free(Id),
    /// Tell the user that the file is no longer lent, if it was shown as lent.
    ShowRemoved(Id),
}

#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug, Default)]
enum Stage {
    /// No picker, no copy, and nobody has asked.
    #[default]
    Idle,
    /// The picker is open.
    Picking,
    /// The viewer is gone, and the picker has been told to close.
    Withdrawing,
    /// The shell is making the copy.
    Copying,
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
                    (Stage::Picking, Action::OpenPicker(next))
                }
                _ => (Stage::Idle, refuse(viewer)),
            },
            (stage, Event::Ask { viewer }) => (stage, refuse(viewer)),

            (stage, Event::ViewerGone { viewer }) if viewer == now.viewer => match stage {
                Stage::Picking => (Stage::Withdrawing, Action::ClosePicker(now)),
                Stage::Copying | Stage::Lent | Stage::Closing => {
                    (Stage::Freeing, Action::Free(now))
                }
                Stage::Idle | Stage::Withdrawing | Stage::Freeing => (stage, Action::Nothing),
            },

            (Stage::Picking, Event::Confirm(id)) if id == now => {
                (Stage::Copying, Action::Copy(now))
            }
            (Stage::Picking, Event::Decline(id)) if id == now => (Stage::Idle, Action::Refuse(now)),
            (Stage::Withdrawing, Event::Confirm(id) | Event::Decline(id)) if id == now => {
                (Stage::Idle, Action::Nothing)
            }

            (Stage::Copying, Event::Copied(id)) if id == now => (Stage::Lent, Action::Lend(now)),
            (Stage::Copying, Event::CopyFailed(id)) if id == now => {
                (Stage::Idle, Action::Refuse(now))
            }

            (Stage::Lent, Event::TakeBack(id)) if id == now => {
                (Stage::Closing, Action::Notify(now))
            }
            (Stage::Closing, Event::TimeUp(id) | Event::TakeBack(id)) if id == now => {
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
            Stage::Picking => 1,
            Stage::Withdrawing => 2,
            Stage::Copying => 3,
            Stage::Lent => 4,
            Stage::Closing => 5,
            Stage::Freeing => 6,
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
            1 => Stage::Picking,
            2 => Stage::Withdrawing,
            3 => Stage::Copying,
            4 => Stage::Lent,
            5 => Stage::Closing,
            6 => Stage::Freeing,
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
