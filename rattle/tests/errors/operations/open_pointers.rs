// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! In a cast between raw pointers, a `_` right behind the `*` is what the context expects, or else what the
//! pointer points to. The same goes for a `_` that is the whole type. No later use can decide otherwise, since
//! a read or a write would silently have another size.

use std::ptr;

fn read_later(bytes: *const u8) -> u32 {
    let pointer = bytes as *const _;
    let value = unsafe { std::ptr::read(pointer) };
    let wide: u32 = value;
    wide
}

fn read_by_a_method(bytes: *const u8) -> u32 {
    let value = unsafe { (bytes as *const _).read() };
    let wide: u32 = value;
    wide
}

fn write_a_literal(byte: *mut u8) {
    unsafe { *(byte as *mut _) = 5 };
}

fn compare(byte: *const u8, wide: u32) -> bool {
    let pointer = byte as *const _;
    unsafe { *pointer == wide }
}

fn copy(bytes: *const u8, words: *mut u32) {
    unsafe { std::ptr::copy_nonoverlapping(bytes as *const _, words, 1) };
}

fn read_with_no_type(bytes: *const u8) -> u32 {
    let value = unsafe { ptr::read(bytes as _) };
    let wide: u32 = value;
    wide
}

fn write_with_no_type(first: *mut u8) {
    unsafe { ptr::write(first as _, 5) };
}

fn read_by_a_second_cast(bytes: *const u8) -> u32 {
    let value = unsafe { ptr::read(bytes as *const _ as *mut _) };
    let wide: u32 = value;
    wide
}

struct Plain(u64);

// These casts wait for a pointer's `_`, and then have to be ones that exist.

fn number_as_char(number: *const u32) -> char {
    unsafe { ptr::read(number as *const _) as char }
}

fn struct_as_number(plain: *const Plain) -> u8 {
    unsafe { ptr::read(plain as *const _) as u8 }
}

fn bool_as_float(is_on: *const bool) -> f64 {
    unsafe { ptr::read(is_on as *const _) as f64 }
}

fn nothing_as_number() -> u8 {
    unsafe { ptr::read(ptr::null() as *const _) as u8 }
}

fn main() {}
