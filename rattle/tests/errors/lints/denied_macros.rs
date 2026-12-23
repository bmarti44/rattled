// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// What a macro of the crate writes counts as its caller's.

macro_rules! read {
    ($pointer:expr) => { unsafe { *$pointer } };
}

fn free(pointer: *const u8) -> u8 {
    read!(pointer)
}

#[deny(unsafe_code)]
mod strict {
    pub fn refused(pointer: *const u8) -> u8 {
        read!(pointer)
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
