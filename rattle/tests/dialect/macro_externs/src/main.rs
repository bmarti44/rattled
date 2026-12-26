// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! The permission of a macro that writes an `extern "C"` block is at its definition, so its calls need none.

#[allow(unproved_code)]
macro_rules! declare {
    ($name:ident) => {
        extern "C" {
            fn $name(number: i32) -> i32;
        }
    };
}

#[allow(unproved_code)]
macro_rules! declare_unsafe {
    ($name:ident) => {
        unsafe extern "C" {
            safe fn $name(number: i32) -> i32;
        }
    };
}

declare!(abs);
declare_unsafe!(isdigit);

mod other {
    blocks::put!();
    blocks::put_unsafe!();
}

#[allow(unproved_code)]
fn main() {
    assert_eq!(unsafe { abs(-3) }, 3);
    assert!(isdigit(48) != 0);
    assert_eq!(unsafe { other::toupper(97) }, 65);
    assert_eq!(other::tolower(65), 97);
}
