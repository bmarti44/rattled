// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! An `extern "C"` block is unsafe code, also where it needs no `unsafe`.

extern "C" {
    fn abs(number: i32) -> i32;
}

macro_rules! declare { ($name:ident) => { extern "C" { fn $name(number: i32) -> i32; } }; }

declare!(labs);

macro_rules! same { ($($it:tt)*) => { $($it)* }; }

same! { extern "C" { fn first(); } }

#[allow(unproved_code)]
extern "C" {
    fn second();
}

#[allow(unproved_code)]
mod permitted {
    extern "C" {
        fn third();
    }
}

extern "C" fn defined() {}
