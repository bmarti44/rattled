// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A constant can't read a static whose type can hold a cell, even if its first value has none.

use std::mem::MaybeUninit;
use std::sync::atomic::AtomicU32;

static LATER: MaybeUninit<AtomicU32> = MaybeUninit::uninit();

enum Slot {
    Empty,
    Full(AtomicU32),
}

static SLOT: (Slot, u32) = (Slot::Empty, 3);

#[derive(Clone, Copy)]
struct Seen(MaybeUninit<u32>, u8);

const OF_NO_VALUE: Seen = unsafe { Seen(*(&raw const LATER as *const MaybeUninit<u32>), 1) };
const OF_A_VARIANT: bool = matches!(SLOT.0, Slot::Empty);
const BESIDE_IT: (u32, u8) = (SLOT.1, 1);

fn main() {}
