// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! The `Condvar` of `.rt` files has code of its own.

use std::lang::rust::native::sync::{Condvar, Mutex};
use std::thread;

fn one_each() {
    let (permits, changed) = (Mutex::new(0), Condvar::new());
    thread::scope(|scope| {
        for _ in 0..2 {
            scope.spawn(|| *changed.wait_while(permits.lock(), |permits| *permits == 0) -= 1);
        }
        for _ in 0..2 {
            *permits.lock() += 1;
            changed.notify_one();
        }
    });
}

fn all() {
    let (is_open, changed) = (Mutex::new(false), Condvar::new());
    thread::scope(|scope| {
        for _ in 0..2 {
            scope.spawn(|| drop(changed.wait_while(is_open.lock(), |is_open| !*is_open)));
        }
        *is_open.lock() = true;
        changed.notify_all();
    });
}

/// Two threads take turns.
fn turns() {
    let (turn, changed) = (Mutex::new(0), Condvar::new());
    let take_turns = |own| {
        for _ in 0..8 {
            *changed.wait_while(turn.lock(), |turn| *turn % 2 != own) += 1;
            changed.notify_one();
        }
    };
    thread::scope(|scope| {
        scope.spawn(|| take_turns(0));
        take_turns(1);
    });
}

fn main() {
    one_each();
    all();
    turns();
}
