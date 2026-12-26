// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A call that ends with the borrow that it makes by itself needs no static, so this crate does without `const_eval`,
//! even in functions with a raw pointer.

use std::mem::{align_of, size_of};

fn is_digit(byte: *const u8, digit: u8) -> bool {
    !byte.is_null() && (b'0'..=b'9').contains(&digit)
}

fn compared(byte: *const u8) -> bool {
    !byte.is_null() && size_of::<u32>() == align_of::<u32>() && (1..=5) == (1..=5)
}

fn shown(byte: *const u8) {
    println!("{}", size_of::<u16>());
    println!("{}", size_of::<u16>().to_string());
    println!("{} {}", byte.is_null(), [size_of::<u8>(), 3].contains(&3));
}

fn asserted(byte: *const u8) {
    assert!(!byte.is_null());
    assert_eq!(size_of::<u32>(), 4);
    assert_eq!(1..=5, 1..=5, "the size is {}", size_of::<u8>());
    assert_ne!(size_of::<u32>(), align_of::<u8>());
    assert_ne!(1..=2, 1..=3);
    let sizes = vec![1, 4];
    assert!(sizes == [1, size_of::<u32>()]);
    assert_eq!(sizes, [1, size_of::<u32>()]);
    debug_assert_eq!(size_of::<u16>(), 2);
    debug_assert_eq!(b'0'..=b'9', b'0'..=b'9');
}

fn main() {
    let byte = b'7';
    println!("{} {}", is_digit(&byte, byte), is_digit(&byte, b'a'));
    println!("{}", compared(&byte));
    shown(&byte);
    asserted(&byte);
}
