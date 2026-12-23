// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Notices for one sleeper of two, for both, and back and forth.

use std::sync::{Condvar, Mutex};
use std::thread;
use std::time::{Duration, Instant};

fn one_each() {
    let (permits, changed) = (Mutex::new(0), Condvar::new());
    thread::scope(|scope| {
        for _ in 0..2 {
            scope.spawn(|| *changed.wait_while(permits.lock().unwrap(), |permits| *permits == 0).unwrap() -= 1);
        }
        for _ in 0..2 {
            *permits.lock().unwrap() += 1;
            changed.notify_one();
        }
    });
}

fn all() {
    let (is_open, changed) = (Mutex::new(false), Condvar::new());
    thread::scope(|scope| {
        for _ in 0..2 {
            scope.spawn(|| drop(changed.wait_while(is_open.lock().unwrap(), |is_open| !*is_open)));
        }
        *is_open.lock().unwrap() = true;
        changed.notify_all();
    });
}

/// Two threads take turns, and one of them would give up after an hour.
fn turns() {
    let (turn, changed) = (Mutex::new(0), Condvar::new());
    let (start, hour) = (Instant::now(), Duration::from_secs(3600));
    thread::scope(|scope| {
        scope.spawn(|| {
            for _ in 0..8 {
                *changed.wait_while(turn.lock().unwrap(), |turn| *turn % 2 == 1).unwrap() += 1;
                changed.notify_one();
            }
        });
        for _ in 0..8 {
            *changed.wait_timeout_while(turn.lock().unwrap(), hour, |turn| *turn % 2 == 0).unwrap().0 += 1;
            changed.notify_one();
        }
    });
    assert!(start.elapsed() < hour);
}

fn main() {
    one_each();
    all();
    turns();
}
