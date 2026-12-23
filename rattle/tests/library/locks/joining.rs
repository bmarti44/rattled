// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A thread is joined by its handle, inside a scope and outside, and by the scope.

use std::thread;
use std::time::Duration;

fn work() -> u32 {
    thread::sleep(Duration::from_millis(20));
    1
}

fn alone() {
    assert_eq!(thread::spawn(work).join().unwrap(), 1);
}

fn scoped() {
    thread::scope(|scope| {
        scope.spawn(work);
        assert_eq!(scope.spawn(work).join().unwrap(), 1);
    });
}

fn main() {
    alone();
    scoped();
}
