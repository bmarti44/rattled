// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A crate that says that it is a program may have a `main` that a macro writes.

#![crate_type = "bin"]

macro_rules! entry {
    ($text:literal) => {
        fn main() {
            println!($text);
        }
    };
}

macro_rules! program {
    ($text:literal) => {
        entry!($text);
    };
}

program!("A macro wrote this.");
