// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! The `eq` of your own type could keep a pointer to what an assertion borrows. So in a function with a raw pointer
//! that lasts for good, as in Rust, and without `const_eval` nothing computes it.

#[derive(PartialEq, Debug)]
struct Digit(u8);

fn compared(byte: *const u8) {
    assert!(!byte.is_null());
    assert_eq!(Digit(1)..=Digit(5), Digit(1)..=Digit(5));
}

fn main() {
    compared(&0);
}
