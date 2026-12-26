// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A crate is a program too if a macro writes its `main`.

#![crate_type = "lib"]
#![crate_type = "bin"]

macro_rules! program {
    () => {
        fn main() {}
    };
}

program!();
