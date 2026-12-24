// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Private statics that another crate's constants read, through a `const fn`.

#![allow(unproved_code)]

use std::sync::atomic::{AtomicU32, Ordering};

static COUNT: AtomicU32 = AtomicU32::new(4);
static LIMITS: [u32; 2] = [7, 8];

#[derive(Clone, Copy)]
pub struct Seen(pub u32);

pub const fn count() -> Seen {
    unsafe { Seen(*(&raw const COUNT as *const u32)) }
}

pub const fn limit() -> Seen {
    Seen(LIMITS[1])
}

pub fn add() {
    COUNT.fetch_add(1, Ordering::Relaxed);
}
