// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Macros that write a whole `extern "C"` block for another crate.

#![allow(unproved_code)]

#[macro_export]
macro_rules! put {
    () => {
        extern "C" {
            pub fn toupper(letter: i32) -> i32;
        }
    };
}

#[macro_export]
macro_rules! put_unsafe {
    () => {
        unsafe extern "C" {
            pub safe fn tolower(letter: i32) -> i32;
        }
    };
}
