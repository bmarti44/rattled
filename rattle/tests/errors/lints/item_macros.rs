// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// What a macro's caller wrote counts as the caller's, and a macro can't set the lint for its caller.

macro_rules! unchanged {
    ($($it:item)*) => { $($it)* };
}

macro_rules! strict {
    ($lint:ident) => {
        #[deny($lint)]
        fn written() {}
    };
}

strict!(unsafe_code);

#[deny(unsafe_code)]
mod inner {
    unchanged! {
        pub fn refused(pointer: *const u8) -> u8 {
            unsafe { *pointer }
        }

        #[allow(unsafe_code)]
        pub fn lifted(pointer: *const u8) -> u8 {
            unsafe { *pointer }
        }
    }
}
