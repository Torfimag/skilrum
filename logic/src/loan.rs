//! Decides when a file is lent to the viewer and when it is taken back.
//!
//! One viewer, one request and one file at a time. This module only decides.
//! The C++ shell carries the decision out: it opens the file picker, hands out
//! the copy and frees it.
//!
//! Anything unexpected, such as an answer to an old request, changes nothing and
//! gives no right.

/// What has happened. The number says which request it is about.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Event {
    /// The viewer asks for a file. It cannot say which one.
    Ask,
    /// The user has confirmed a file in the picker, and the copy is ready.
    Confirm(u32),
    /// The user said no, or something failed before the file was lent.
    Decline(u32),
    /// The user takes the file back.
    TakeBack,
    /// The time the viewer has to let go is over.
    TimeUp(u32),
    /// The viewer has stopped, or has been started again.
    ViewerGone,
}

/// What the shell must do now.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Action {
    Nothing,
    /// Open the picker for the request with this number.
    OpenPicker(u32),
    ClosePicker,
    /// Give the viewer the copy.
    Lend,
    /// Tell the viewer "not granted", without a reason.
    Refuse,
    /// Tell the viewer "taken back", and start the clock for `TimeUp`.
    Notify,
    /// Free the copy, whatever the viewer is doing.
    Free,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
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
}

#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
pub struct Loan {
    stage: Stage,
    /// The latest request. Numbers are given here, never by the viewer, and are
    /// never used again. That is why an old answer cannot match a new request.
    request: u32,
}

impl Loan {
    /// Nothing is lent, and there are no numbers left for new requests.
    pub const ENDED: Self = Self {
        stage: Stage::Idle,
        request: u32::MAX,
    };

    pub fn step(&mut self, event: Event) -> Action {
        let current = self.request;
        let (stage, action) = match (self.stage, event) {
            (Stage::Idle, Event::Ask) => match current.checked_add(1) {
                Some(next) => {
                    self.request = next;
                    (Stage::Asked, Action::OpenPicker(next))
                }
                None => (Stage::Idle, Action::Refuse),
            },

            (Stage::Asked, Event::Confirm(n)) if n == current => (Stage::Lent, Action::Lend),
            (Stage::Asked, Event::Decline(n)) if n == current => (Stage::Idle, Action::Refuse),
            (Stage::Asked, Event::ViewerGone) => (Stage::Idle, Action::ClosePicker),

            (Stage::Lent, Event::TakeBack) => (Stage::Closing, Action::Notify),
            (Stage::Closing, Event::TimeUp(n)) if n == current => (Stage::Idle, Action::Free),
            (Stage::Lent | Stage::Closing, Event::ViewerGone) => (Stage::Idle, Action::Free),

            (stage, _) => (stage, Action::Nothing),
        };
        self.stage = stage;
        action
    }

    /// The stage and the request as plain numbers, for the C++ shell to keep.
    pub fn to_raw(self) -> (u32, u32) {
        let stage = match self.stage {
            Stage::Idle => 0,
            Stage::Asked => 1,
            Stage::Lent => 2,
            Stage::Closing => 3,
        };
        (stage, self.request)
    }

    /// `None` if the stage is not one that `to_raw` gives.
    pub fn from_raw(stage: u32, request: u32) -> Option<Self> {
        let stage = match stage {
            0 => Stage::Idle,
            1 => Stage::Asked,
            2 => Stage::Lent,
            3 => Stage::Closing,
            _ => return None,
        };
        Some(Self { stage, request })
    }
}
