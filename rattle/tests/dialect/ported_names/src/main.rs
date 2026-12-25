// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Names that older libraries use.

#![allow(deprecated)]

use std::alloc::{Layout, LayoutErr};
use std::mem::MaybeUninit;
use std::sync::atomic::{
    ATOMIC_BOOL_INIT, ATOMIC_ISIZE_INIT, ATOMIC_USIZE_INIT, AtomicBool, AtomicIsize, AtomicUsize, Ordering,
};
use std::sync::{ONCE_INIT, Once};

static START: Once = ONCE_INIT;
static COUNT: AtomicUsize = ATOMIC_USIZE_INIT;
static LEVEL: AtomicIsize = ATOMIC_ISIZE_INIT;
static IS_DONE: AtomicBool = ATOMIC_BOOL_INIT;

fn layout(align: usize) -> Result<Layout, LayoutErr> {
    Layout::from_size_align(8, align)
}

#[derive(Debug)]
struct Room {
    _place: MaybeUninit<u8>,
}

fn main() {
    for _ in 0..3 {
        START.call_once(|| {
            COUNT.fetch_add(1, Ordering::Relaxed);
        });
    }
    assert!(START.is_completed() && !ONCE_INIT.is_completed());
    assert_eq!(COUNT.load(Ordering::Relaxed), 1);
    assert_eq!(LEVEL.fetch_sub(1, Ordering::Relaxed), 0);
    assert!(!IS_DONE.swap(true, Ordering::Relaxed));
    assert!(layout(8).is_ok() && layout(3).is_err());

    assert!(format!("{:?}", Room { _place: MaybeUninit::uninit() }).contains("MaybeUninit"));
    let builder = std::thread::Builder::new().name("worker".into());
    assert!(format!("{builder:?}").contains("worker"));
}
