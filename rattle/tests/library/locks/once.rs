// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! All but one of the threads wait for that one's work.

use std::sync::atomic::{AtomicU32, Ordering::Relaxed};
use std::sync::{Barrier, LazyLock, Once};
use std::thread;
use std::time::Duration;

fn main() {
    let (runs, end) = (AtomicU32::new(0), Barrier::new(3));
    let work = || {
        thread::sleep(Duration::from_millis(20));
        runs.fetch_add(1, Relaxed)
    };
    let (once, lazy) = (Once::new(), LazyLock::new(work));
    thread::scope(|scope| {
        for _ in 0..3 {
            scope.spawn(|| {
                once.call_once(|| assert_eq!(work(), 0));
                end.wait();
                assert_eq!(*lazy, 1);
                end.wait();
            });
        }
    });
}
