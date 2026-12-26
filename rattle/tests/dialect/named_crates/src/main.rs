// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A crate can say its name and its type, if the build says the same.

#![crate_name = "named_crates"]
#![crate_type = "bin"]

fn main() {
    assert_eq!(named_library::number(), 7);
}
