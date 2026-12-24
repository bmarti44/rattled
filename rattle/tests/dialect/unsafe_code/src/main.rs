// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Under `deny(unsafe_code)`, what allows it can have it, and another crate's macro can write it.

#![cfg_attr(debug_assertions, deny(unsafe_code))]
#![cfg_attr(not(debug_assertions), deny(unused, unsafe_code))]
#![deny(missing_docs)]
#![allow(unproved_code)]

fn main() {
    println!("{}", pointers::first_of!([1u8, 2]));
    println!("{}", raw::second(&[3, 4]));
    println!("{}", Bytes([5, 6]).last());
    println!("{}", call(Bytes::same, 7));
    println!("{}", raw::first(&[8, 9]));
}

mod raw {
    #![allow(unsafe_code)]

    macro_rules! read {
        ($pointer:expr) => { unsafe { *$pointer } };
    }

    pub fn second(bytes: &[u8; 2]) -> u8 {
        let pointer: *const u8 = &bytes[1];
        read!(pointer)
    }

    macro_rules! reader {
        ($name:ident) => { fn $name(pointer: *const u8) -> u8 { unsafe { *pointer } } };
    }

    pub fn first(bytes: &[u8; 2]) -> u8 {
        reader!(get);
        get(&bytes[0])
    }
}

struct Bytes([u8; 2]);

impl Bytes {
    #[allow(unsafe_code)]
    fn last(&self) -> u8 {
        let pointer: *const u8 = &self.0[1];
        unsafe { *pointer }
    }

    #[allow(unsafe_code)]
    unsafe fn same(value: u8) -> u8 {
        value
    }
}

/// The type of an unsafe function isn't unsafe code.
#[expect(unsafe_code)]
fn call(function: unsafe fn(u8) -> u8, value: u8) -> u8 {
    unsafe { function(value) }
}
