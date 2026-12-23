// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A thread parks until another wakes it, which counts even if it comes first.

use std::thread;
use std::time::Duration;

fn main() {
    thread::scope(|scope| {
        let child = scope.spawn(|| thread::park());
        thread::sleep(Duration::from_millis(20));
        child.thread().unpark();
    });
}
