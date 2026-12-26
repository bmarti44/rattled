// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Before the edition of 2024, an `extern "C"` block needs no `unsafe`.

#![allow(unproved_code)]

use std::ffi::c_int;

extern "C" {
    fn abs(number: c_int) -> c_int;

    #[link_name = "toupper"]
    pub(crate) fn upper(letter: c_int) -> c_int;
}

unsafe extern "C" {
    safe fn tolower(letter: c_int) -> c_int;
}

mod inner {
    extern "C" {
        pub fn isdigit(letter: super::c_int) -> super::c_int;
    }
}

macro_rules! declare {
    ($name:ident) => {
        extern "C" {
            fn $name(letter: c_int) -> c_int;
        }
    };
}

declare!(isspace);

macro_rules! by_abi {
    ($abi:literal) => {
        extern $abi {
            fn isupper(letter: c_int) -> c_int;
        }
    };
}

by_abi!("C");

macro_rules! by_body {
    ($body:tt) => { extern "C" $body };
}

by_body!({
    fn islower(letter: c_int) -> c_int;
});

macro_rules! by_word {
    ($word:tt) => {
        $word "C" {
            fn isalpha(letter: c_int) -> c_int;
        }
    };
}

by_word!(extern);

fn main() {
    assert_eq!(unsafe { abs(-3) }, 3);
    assert_eq!(unsafe { upper(97) }, 65);
    assert_eq!(tolower(65), 97);
    assert!(unsafe { inner::isdigit(48) } != 0);
    assert!(unsafe { isspace(48) } == 0);
    assert!(unsafe { isupper(48) + islower(48) + isalpha(48) } == 0);

    let function: unsafe extern "C" fn(c_int) -> c_int = abs;
    assert_eq!(unsafe { function(-4) }, 4);
}
