// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! The same in the edition 2024, where each block has an `unsafe`.

#[allow(unproved_code)]
macro_rules! declare_unsafe {
    ($name:ident) => {
        unsafe extern "C" {
            safe fn $name(number: i32) -> i32;
        }
    };
}

declare_unsafe!(isdigit);

mod other {
    blocks::put_unsafe!();
}

fn main() {
    assert!(isdigit(48) != 0);
    assert_eq!(other::tolower(65), 97);
}
