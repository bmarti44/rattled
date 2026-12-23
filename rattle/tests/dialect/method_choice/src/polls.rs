// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A future that has a `poll` of its own.

use std::future::Future;
use std::pin::Pin;
use std::task::{Context, Poll, Waker};

struct Ready;

impl Ready {
    fn poll(&self, _: &mut Context<'_>) -> &'static str {
        "its own poll"
    }
}

impl Future for Ready {
    type Output = u8;

    fn poll(self: Pin<&mut Self>, _: &mut Context<'_>) -> Poll<u8> {
        Poll::Ready(1)
    }
}

pub fn show() {
    let mut cx = Context::from_waker(Waker::noop());
    println!("{}", Box::new(Ready).poll(&mut cx));
    println!("{}", (&mut Ready).poll(&mut cx));
    println!("{:?}", Pin::new(&mut Ready).poll(&mut cx));
}
