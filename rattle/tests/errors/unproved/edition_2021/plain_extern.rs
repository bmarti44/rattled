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

// A macro can get the block in pieces.
macro_rules! by_abi { ($abi:literal) => { extern $abi { fn by_abi(); } }; }

by_abi!("C");

macro_rules! by_body { ($body:tt) => { extern "C" $body }; }

by_body!({ fn by_body(); });

macro_rules! by_word { ($word:tt) => { $word "C" { fn by_word(); } }; }

by_word!(extern);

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

// These write no such block.
macro_rules! others { () => { extern crate std as other; extern "C" fn written() {} }; }

others!();

same! { extern "C" fn passed() {} }
