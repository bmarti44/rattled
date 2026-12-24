// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// A level that a macro's caller hands to it is for what the caller writes, however the macro spells it.

#![allow(unproved_code)]

macro_rules! noted {
    ($(#[$note:meta])* $name:ident $body:block) => { $(#[$note])* fn $name() -> u8 $body };
}

macro_rules! leveled {
    ($level:ident $name:ident $body:block) => { #[$level(unproved_code)] fn $name() -> u8 $body };
}

macro_rules! writes {
    ($(#[$note:meta])* $name:ident) => { $(#[$note])* unsafe fn $name() {} };
}

noted!(#[deny(unproved_code)] first { unsafe { *(&1 as *const u8) } });
leveled!(forbid second { unsafe { *(&2 as *const u8) } });

// The macro has the permission for its own.
writes!(#[deny(unproved_code)] third);
