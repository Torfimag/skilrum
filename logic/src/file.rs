//! Decides whether a file in the user's folder may be lent.
//!
//! The shell asks the file server what is behind the name and how big it is, and does
//! what the answer here says before it opens anything. What the file is called is not
//! asked for, and neither is what it holds: a name says nothing about the content.

/// The largest file that can be lent, in bytes. Rule R6.
pub const MAX_SIZE: u64 = 1024 * 1024;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Answer {
    Lend,
    /// A link, a folder or a device. A link is not followed, not even to a file in the
    /// same folder.
    NotAFile,
    /// Nothing to show. Pipes and other special files also look like this, and to open
    /// one of them can mean to wait for ever.
    Empty,
    TooBig,
}

/// `is_file` is true only for what the file server calls an ordinary file.
pub fn judge(is_file: bool, size: u64) -> Answer {
    match size {
        _ if !is_file => Answer::NotAFile,
        0 => Answer::Empty,
        1..=MAX_SIZE => Answer::Lend,
        _ => Answer::TooBig,
    }
}
