// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Readers wait for writers, and writers for both. A writer that becomes a reader lets the others in.

use std::sync::{Barrier, RwLock, RwLockWriteGuard};
use std::thread;
use std::time::Duration;

fn in_turn() {
    let (count, end) = (RwLock::new(0), Barrier::new(4));
    thread::scope(|scope| {
        for _ in 0..2 {
            scope.spawn(|| {
                let mut held = count.write().unwrap();
                thread::sleep(Duration::from_millis(20));
                *held += 1;
                drop(held);
                end.wait();
            });
            scope.spawn(|| {
                let held = count.read().unwrap();
                thread::sleep(Duration::from_millis(20));
                assert!(*held <= 2);
                drop(held);
                end.wait();
            });
        }
    });
    assert_eq!(count.into_inner().unwrap(), 2);
}

fn downgraded() {
    let (count, end) = (RwLock::new(0), Barrier::new(3));
    let held = count.write().unwrap();
    thread::scope(|scope| {
        for _ in 0..2 {
            scope.spawn(|| {
                let _held = count.read().unwrap();
                end.wait();
            });
        }
        thread::sleep(Duration::from_millis(20));
        let _held = RwLockWriteGuard::downgrade(held);
        end.wait();
    });
}

fn main() {
    in_turn();
    downgraded();
}
