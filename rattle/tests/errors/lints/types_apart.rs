// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// A macro can take the type `unsafe fn()` apart, so in its call each `unsafe` counts.

macro_rules! split {
    ($first:tt fn ($($rest:tt)*)) => { $first { $($rest)* } };
}

macro_rules! make {
    ($dollar:tt $name:ident) => {
        macro_rules! $name {
            ($dollar first:tt fn ($dollar($dollar rest:tt)*)) => { $dollar first { $dollar($dollar rest)* } };
        }
    };
}

make!($ written);

type Function = unsafe fn() -> u8;

#[forbid(unsafe_code)]
mod strict {
    pub fn by_a_macro() -> u8 {
        split!(unsafe fn (*(&3u8 as *const u8)))
    }

    pub fn by_a_written_macro() -> u8 {
        written!(unsafe fn (*(&3u8 as *const u8)))
    }

    // Rust takes this one, as nothing here is unsafe code. An alias is the way out.
    pub fn harmless(function: unsafe fn() -> u8) -> bool {
        matches!(Some::<unsafe fn() -> u8>(function), Some(_))
    }

    pub fn with_an_alias(function: unsafe fn() -> u8) -> bool {
        matches!(Some::<super::Function>(function), Some(_))
    }
}

mod inner {
    pub struct Bytes;

    #[deny(unsafe_code)]
    impl Bytes {
        pub fn first() -> u8 {
            split!(unsafe fn (*(&3u8 as *const u8)))
        }
    }

    pub fn allowed() -> u8 {
        split!(unsafe fn (*(&3u8 as *const u8)))
    }
}
