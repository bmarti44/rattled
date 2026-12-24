// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// What a macro of the crate writes counts as its caller's.

macro_rules! read {
    ($pointer:expr) => { unsafe { *$pointer } };
}

// Another macro could take this type apart.
macro_rules! typed {
    ($function:expr) => { Some::<unsafe fn() -> u8>($function) };
}

#[macro_derive(attributes(number))]
macro_rules! Named {
    derive() (struct $name:ident(#[number($it:expr)] $ty:ty);) => { impl $name { fn number() -> u8 { $it } } };
}

fn free(pointer: *const u8) -> u8 {
    read!(pointer)
}

#[deny(unsafe_code)]
mod strict {
    pub fn refused(pointer: *const u8) -> u8 {
        read!(pointer)
    }

    pub fn has_the_type(function: unsafe fn() -> u8) -> bool {
        typed!(function).is_some()
    }

    pub fn derived() -> u8 {
        #[derive(Named)]
        struct Holder(#[number(3)] u8);
        Holder::number()
    }

    pub fn own(pointer: *const u8) -> u8 {
        macro_rules! again {
            ($it:expr) => { unsafe { *$it } };
        }
        again!(pointer)
    }
}

mod inner {
    // An item's own `deny` counts for the macros in it too.
    #[deny(unsafe_code)]
    pub fn refused(pointer: *const u8) -> u8 {
        read!(pointer)
    }
}
