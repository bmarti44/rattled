// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Threads that hold standard output keep the others out.

use std::io::{Write, stdout};
use std::sync::Barrier;
use std::thread;
use std::time::Duration;

fn main() {
    let end = Barrier::new(3);
    thread::scope(|scope| {
        for _ in 0..3 {
            scope.spawn(|| {
                let mut output = stdout().lock();
                thread::sleep(Duration::from_millis(20));
                output.write_all(b"line\n").unwrap();
                drop(output);
                end.wait();
            });
        }
    });
}
