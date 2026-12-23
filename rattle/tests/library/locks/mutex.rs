// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! While one of four threads holds the lock, one sleeps on it, one waits to be the next to do so, and one queues.

use std::sync::{Barrier, Mutex};
use std::thread;
use std::time::Duration;

fn main() {
    let (count, end) = (Mutex::new(0), Barrier::new(4));
    thread::scope(|scope| {
        for _ in 0..4 {
            scope.spawn(|| {
                let mut held = count.lock().unwrap();
                thread::sleep(Duration::from_millis(20));
                *held += 1;
                drop(held);
                end.wait();
            });
        }
    });
    assert_eq!(count.into_inner().unwrap(), 4);
}
