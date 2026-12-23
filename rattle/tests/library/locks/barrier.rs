// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Three threads meet twice.

use std::sync::Barrier;
use std::sync::atomic::{AtomicU32, Ordering::Relaxed};
use std::thread;

fn main() {
    let (barrier, leaders) = (Barrier::new(3), AtomicU32::new(0));
    thread::scope(|scope| {
        for _ in 0..3 {
            scope.spawn(|| {
                for _ in 0..2 {
                    leaders.fetch_add(barrier.wait().is_leader() as u32, Relaxed);
                }
            });
        }
    });
    assert_eq!(leaders.into_inner(), 2);
}
