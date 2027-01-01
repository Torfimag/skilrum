//! Rules and decisions that do not need Genode.
//!
//! No standard library, no memory allocation and no `unsafe`. The C++ shell
//! calls this code through the crate `boundary`.
//!
//! Tests are named after the rule they check, for example
//! `r16_an_approval_works_once`. See `docs/regler.md`.

#![no_std]

pub mod file;
pub mod loan;
pub mod name;
