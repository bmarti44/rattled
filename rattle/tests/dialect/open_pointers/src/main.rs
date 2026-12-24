// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Casts to `*const _` and `*mut _`.

#![allow(unproved_code)]

fn is_null(pointer: *const std::ffi::c_void) -> bool {
    pointer.is_null()
}

struct Aimed {
    pointer: *const u8,
}

#[derive(Clone, Copy)]
enum State {
    Off = 3,
    On = 7,
}

/// The cast to a number waits until the pointer's `_` is known.
fn number_of(state: *const State) -> u8 {
    unsafe { std::ptr::read(state as *const _) as u8 }
}

/// Any integer can be cast to a pointer here.
fn pointer_at(address: *const u32) -> *const u8 {
    unsafe { std::ptr::read(address as *const _) as *const u8 }
}

/// Only later code decides a `_` further inside, as in Rust.
fn retag(pair: *const (u8, u8)) -> *const (u8, i8) {
    let second = pair as *const (_, i8);
    second
}

/// A `_` is what the context expects, or else what the pointer points to.
fn main() {
    let mut words = [0x0201u16, 0x0403];
    let first = &raw mut words as *mut u16;
    let same = first as *const _;
    assert!(unsafe { size_of_val(&*same) == 2 && std::ptr::read(same) == words[0] });

    let aimed = Aimed { pointer: first as *const _ };
    assert!(unsafe { *aimed.pointer } == 1 && !is_null(first as *const _));
    assert!(unsafe { *(first as *const _ as *const u8) } == 1);

    let bytes: &[u8] = unsafe { std::slice::from_raw_parts(first as *const _, 4) };
    assert!(bytes == [1, 2, 3, 4]);

    let mut copies = [0u16; 2];
    unsafe { std::ptr::copy_nonoverlapping(first as *const _, &raw mut copies as *mut u16, 2) };
    assert!(copies == words);

    let first_byte: *const u8 = first as _;
    assert!(unsafe { *first_byte == 1 && std::ptr::read(first as _) == words[0] });
    // The result's type is known before the argument.
    let both: u32 = unsafe { std::ptr::read_unaligned(first as *const _) };
    assert!(both == 0x0403_0201);
    assert!(number_of(&State::On) == 7 && number_of(&State::Off) == 3);
    assert!(pointer_at(&5) as usize == 5);
    assert!(unsafe { *retag(&(1, 255)) } == (1, -1));
}
