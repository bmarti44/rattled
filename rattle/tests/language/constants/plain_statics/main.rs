// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A constant may read a static whose type can't hold a cell, also behind a pointer or a private field,
//! or if the static is another crate's own.

#![allow(unproved_code)]

use counter::Seen;
use std::sync::atomic::{AtomicU32, Ordering};
use std::time::Duration;

struct Aimed(*const u32, u32);

unsafe impl Sync for Aimed {}

static AIMED: Aimed = Aimed(std::ptr::null(), 7);
static PAUSE: Duration = Duration::from_millis(1500);
static NAMES: [Option<&str>; 2] = [Some("one"), None];
static COUNT: AtomicU32 = AtomicU32::new(4);
static LENT: (&AtomicU32, u32) = (&COUNT, 5);

const OF_A_POINTER: (u32, u8) = (AIMED.1, 1);
const OF_A_DURATION: (Duration, u8) = (PAUSE, 2);
const OF_NAMES: (Option<&str>, u8) = (NAMES[0], 3);
const BESIDE_A_REFERENCE: (u32, u8) = (LENT.1, 4);
const OF_A_PRIVATE_ONE: Seen = counter::limit();
const ADDRESS: &AtomicU32 = &COUNT;

fn main() {
    ADDRESS.store(6, Ordering::Relaxed);
    println!("{} {:?} {:?}", OF_A_POINTER.0, OF_A_DURATION.0, OF_NAMES.0);
    println!("{} {} {}", BESIDE_A_REFERENCE.0, COUNT.load(Ordering::Relaxed), OF_A_PRIVATE_ONE.0);
}
