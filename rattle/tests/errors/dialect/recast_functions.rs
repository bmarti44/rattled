// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

use std::mem::{transmute, transmute_copy};

#[repr(transparent)]
struct Id(u64);

fn number(id: Id) -> u64 {
    id.0
}

fn make(number: u64) -> Id {
    Id(number)
}

fn is_there(it: Option<&u8>) -> bool {
    it.is_some()
}

fn length(text: &str) -> usize {
    text.len()
}

fn main() {
    let first = unsafe { transmute::<fn(Id) -> u64, fn(u64) -> u64>(number) };
    let second: fn(u64) -> u64 = unsafe { transmute(make as fn(u64) -> Id) };
    let third = unsafe { transmute::<fn(Option<&u8>) -> bool, fn(*const u8) -> bool>(is_there) };
    let fourth: fn(u64) -> u64 = unsafe { transmute_copy(&(number as fn(Id) -> u64)) };

    let maybe = Some(number as fn(Id) -> u64);
    let fifth = unsafe { transmute::<Option<fn(Id) -> u64>, Option<fn(u64) -> u64>>(maybe) };
    let pair = (1u64, [number as fn(Id) -> u64]);
    let sixth: (u64, [fn(u64) -> u64; 1]) = unsafe { transmute(pair) };
    let seventh: &fn(u64) -> u64 = unsafe { transmute(&pair.1[0]) };
    let eighth: &[fn(u64) -> u64] = unsafe { transmute(&pair.1[..]) };
    let mut list = [number as fn(Id) -> u64];
    let ninth: &mut [fn(u64) -> u64] = unsafe { transmute(&mut list[..]) };

    let safe = unsafe { transmute::<Option<fn(Id) -> u64>, Option<unsafe fn(Id) -> u64>>(maybe) };
    let ids: [Option<u64>; 2] = unsafe { transmute([Some(Id(1)), None]) };
    let bytes = unsafe { transmute::<fn(&str) -> usize, fn(&[u8]) -> usize>(length) };
    let same = unsafe { transmute::<fn(Id) -> u64, unsafe fn(Id) -> u64>(number) };
    let address = unsafe { transmute::<fn(Id) -> u64, usize>(number) };
}
