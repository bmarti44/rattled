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

#[deny(unsafe_code)]
mod written {
    // It counts where it stands, even if a macro writes it into another. A pattern is no code.
    macro_rules! make {
        ($name:ident ($($pattern:tt)*) $($body:tt)*) => {
            macro_rules! $name { ($($pattern)*) => { $($body)* } }
        };
    }

    make!(first () unsafe fn refused() {});
    make!(second (unsafe) #[unsafe(no_mangle)] extern "C" fn refused_too() {});
    make!(typed () type Function = unsafe fn(););

    #[allow(unsafe_code)]
    mod lower {
        make!(third () unsafe fn lifted() {});
    }
}
