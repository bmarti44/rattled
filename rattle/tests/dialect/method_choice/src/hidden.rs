// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A trait's methods and a type's own that have the names of the library's.

use std::pin::Pin;
use std::task::{Context, Poll};

trait LimitedPush {
    fn try_push(&mut self, value: u8) -> Result<(), u8>;
}

impl LimitedPush for Vec<u8> {
    fn try_push(&mut self, value: u8) -> Result<(), u8> {
        Err(value)
    }
}

/// Rust's `f64` has a `sqrt` too, and it comes first in both.
trait Root {
    fn sqrt(self) -> f64;
}

impl Root for f64 {
    fn sqrt(self) -> f64 {
        -1.0
    }
}

trait Size {
    fn len(self) -> &'static str;
}

struct Lock;

/// The type's own comes first, as in Rust.
impl Lock {
    fn len(&self) -> &'static str {
        "the type's own"
    }
}

impl Size for &Lock {
    fn len(self) -> &'static str {
        "the trait's"
    }
}

struct Download;

impl Future for Download {
    type Output = ();

    fn poll(self: Pin<&mut Self>, _: &mut Context<'_>) -> Poll<()> {
        Poll::Ready(())
    }
}

/// The library's `Future` has a `finish` too.
impl Download {
    fn finish(&self) -> &'static str {
        "its own finish"
    }
}

pub fn show() {
    let mut numbers = vec![1u8];
    println!("{:?} {numbers:?}", LimitedPush::try_push(&mut numbers, 2));
    println!("{:?} {}", 4f64.sqrt(), Lock.len());

    let boxed = Box::new(Download);
    println!("{}, {}", Download.finish(), (*boxed).finish());
}
