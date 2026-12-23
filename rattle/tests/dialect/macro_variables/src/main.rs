// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A variable that one of the library's macros binds never stands for the caller's item of that name.

#![allow(non_camel_case_types, non_upper_case_globals)]

use std::cell::Cell;
use std::pin::pin;
use std::task::{Poll, ready};

thread_local! {
    static DROPS: Cell<u8> = const { Cell::new(0) };
}

#[derive(Debug, PartialEq)]
struct value;

impl Drop for value {
    fn drop(&mut self) {
        DROPS.set(DROPS.get() + 1);
    }
}

#[derive(Debug, PartialEq)]
struct left;

#[derive(Debug, PartialEq)]
struct right;

const text: String = String::new();

fn drops_of(run: impl FnOnce()) -> u8 {
    DROPS.set(0);
    run();
    DROPS.get()
}

fn take(poll: Poll<value>) -> Poll<value> {
    Poll::Ready(ready!(poll))
}

fn main() {
    assert_eq!(drops_of(|| drop(dbg!(value))), 1);
    assert_eq!(drops_of(|| drop(take(Poll::Ready(value)))), 1);
    assert_eq!(drops_of(|| assert!(take(Poll::Pending).is_pending())), 0);
    assert_eq!(
        drops_of(|| {
            let kept = value;
            assert_eq!(*pin!(kept), value);
        }),
        2
    );

    assert_eq!(left, left);
    assert_eq!(right, right, "{}", text);
    assert_eq!(format!("{text}{:?}", left), "left");
}
