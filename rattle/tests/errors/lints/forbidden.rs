// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Neither the crate nor its other modules may have unsafe code. The type of an unsafe function is none.

#![forbid(unsafe_code)]

unsafe trait Plain {
    unsafe fn first(bytes: &[u8]) -> u8;
}

unsafe impl Plain for u8 {
    unsafe fn first(bytes: &[u8]) -> u8 {
        unsafe { *bytes.as_ptr() }
    }
}

unsafe extern "C" {
    fn abs(value: i32) -> i32;
}

#[unsafe(no_mangle)]
extern "C" fn exported() {}

fn call(function: unsafe fn(u8) -> u8) -> u8 {
    let doubled = || unsafe { function(1) } * 2;
    doubled()
}

fn has_items() {
    mod inner {
        pub fn get(value: &u8) -> u8 {
            let pointer: *const u8 = value;
            unsafe { *pointer }
        }
    }
    println!("{}", unsafe { call(plain) });
}

macro_rules! unsafe_in_a_name {
    () => { fn plain(value: u8) -> u8 { value } };
}

unsafe_in_a_name!();

mod part {
    pub const FIRST: u8 = unsafe { *(&7 as *const u8) };

    #[allow(unsafe_code)]
    pub fn second() {}
}
