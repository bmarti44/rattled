// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// A macro can take the type `unsafe fn()` apart, so in its call and its rules each `unsafe` counts.

macro_rules! split {
    ($first:tt fn ($($rest:tt)*)) => { $first { $($rest)* } };
}

macro_rules! own { () => { split!(unsafe fn (*(&3u8 as *const u8))) }; }

fn refused() -> u8 {
    split!(unsafe fn (*(&3u8 as *const u8)))
}

fn harmless(function: unsafe fn() -> u8) -> bool {
    matches!(Some::<unsafe fn() -> u8>(function), Some(_))
}

type Function = unsafe fn() -> u8;

fn with_an_alias(function: unsafe fn() -> u8) -> bool {
    matches!(Some::<Function>(function), Some(_))
}

#[allow(unproved_code)]
fn permitted() -> u8 {
    split!(unsafe fn (*(&3u8 as *const u8)))
}

#[allow(unproved_code)]
mod inner {
    pub fn permitted() -> u8 {
        split!(unsafe fn (*(&3u8 as *const u8)))
    }
}
