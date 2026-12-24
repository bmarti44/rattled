// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: `async` closures in a `Some`.

//! An `async` closure's future owns the arguments until it ends, and runs the body when it is polled.

use std::future::Future;
use std::task::{Context, Poll, Waker};

struct Loud(u8);

impl Loud {
    fn number(&self) -> u8 {
        self.0
    }
}

impl Drop for Loud {
    fn drop(&mut self) {
        println!("drop {}", self.0);
    }
}

fn run<F: Future>(future: F) -> Option<F::Output> {
    let mut pinned = Box::pin(future);
    match pinned.as_mut().poll(&mut Context::from_waker(Waker::noop())) {
        Poll::Ready(output) => Some(output),
        Poll::Pending => None,
    }
}

fn twice<F: Fn(u8) -> R, R: Future<Output = u8>>(call: F) -> (Option<u8>, Option<u8>) {
    (run(call(1)), run(call(2)))
}

fn once<F: FnOnce(u8) -> R, R: Future>(call: F) -> Option<R::Output> {
    let future = call(3);
    println!("called");
    run(future)
}

fn once_in_some<F: FnOnce() -> R, R: Future<Output = usize>>(call: Option<F>) -> R {
    call.unwrap()()
}

fn same_in_some<F: FnOnce(u8) -> R, R>(call: Option<F>) -> F {
    call.unwrap()
}

async fn double(x: u8) -> u8 {
    x * 2
}

fn arguments() {
    let call = async |_kept: Loud, _: Loud, (first, _): (u8, Loud), last: u8| {
        println!("body");
        first + last
    };
    let future = call(Loud(1), Loud(2), (10, Loud(3)), 20);
    println!("called");
    println!("{:?}", run(future));

    drop(call(Loud(4), Loud(5), (0, Loud(6)), 0));
    println!("never polled");
}

fn captures() {
    let (name, step) = (String::from("four"), 5u8);
    println!("{:?}", twice(async |x| double(x).await + name.len() as u8));
    let add = async move |x: u8| x + step;
    println!("{:?} {:?}", run(add(1)), run(add(2)));

    let mut total = 0u8;
    once(async |x| total += x);
    println!("{total}");

    let owned = Loud(7);
    println!("{:?}", once(async move |x| owned.number() + x));

    let part = Loud(9);
    println!("{:?}", once(async move |x| part.0 + x));

    let taken = Loud(8);
    let call = async || drop(taken);
    let future = call();
    println!("called");
    run(future);
}

/// Its future borrows nothing from it, though `Some` doesn't ask for an `FnOnce`.
fn in_some() {
    let text = String::from("seven c");
    println!("{:?}", run(once_in_some(Some(async move || text.len()))));
}

/// Without `move`, its futures borrow what the closure borrows, so it can be called again.
fn in_some_twice() {
    let text = String::from("seven c");
    let call = same_in_some(Some(async |x| text.len() as u8 + x));
    println!("{:?}", twice(call));

    let mut total = 0u8;
    println!("{:?}", run(once_in_some(Some(async || { total += 6; total as usize }))));
    println!("{total}");
}

fn results() {
    let early = async |x: u8| -> Result<u8, u8> {
        if x == 0 {
            return Err(0);
        }
        Ok(double(x).await)
    };
    println!("{:?} {:?}", run(early(0)), run(early(4)));

    let length = async |text: &str| text.len();
    println!("{:?}", run(length("three")));
}

async fn nested() -> u8 {
    let base = 1u8;
    let outer = async |x: u8| {
        let inner = async |y: u8| x + y + base;
        inner(2).await + inner(3).await
    };
    outer(10).await
}

macro_rules! adder {
    ($by:expr) => {
        async move |value: u8| value + $by
    };
}

fn main() {
    arguments();
    captures();
    results();
    in_some();
    in_some_twice();
    println!("{:?} {:?}", run(nested()), run(adder!(2)(3)));
}
