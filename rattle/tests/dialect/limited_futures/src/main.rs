// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A future that polls another one, which borrows. Its `poll` takes a `Pin<&mut Self>`, whose alias has a bound on the
//! reference. That adds nothing to what the trait's `poll` asks of a caller, so a proof of each `await` is found.

use std::cell::Cell;
use std::future::Future;
use std::pin::{Pin, pin};
use std::task::{Context, Poll, Waker};

fn block_on<F: Future>(future: F) -> F::Output {
    let mut future = pin!(future);
    let mut context = Context::from_waker(Waker::noop());
    loop {
        if let Poll::Ready(output) = future.as_mut().poll(&mut context) {
            return output;
        }
    }
}

/// Gives up after so many polls. It follows `Timeout` in `src/runtime.rs` of chalfel/coil at b17639719b (Apache-2.0).
struct Limited<F> {
    inner: Pin<Box<F>>,
    left: u32,
}

impl<F: Future> Future for Limited<F> {
    type Output = Option<F::Output>;

    fn poll(mut self: Pin<&mut Self>, context: &mut Context<'_>) -> Poll<Option<F::Output>> {
        if let Poll::Ready(output) = self.inner.as_mut().poll(context) {
            return Poll::Ready(Some(output));
        }
        if self.left == 0 {
            return Poll::Ready(None);
        }
        self.left -= 1;
        Poll::Pending
    }
}

struct Gate {
    closed_for: Cell<u32>,
}

impl Gate {
    fn limit<F: Future>(&self, left: u32, inner: F) -> Limited<F> {
        Limited { inner: Box::pin(inner), left }
    }

    fn pass(&self) -> Pass<'_> {
        Pass { gate: self }
    }

    async fn fill(&self, buffer: &mut [u8]) -> usize {
        self.pass().await;
        buffer.fill(7);
        buffer.len()
    }
}

struct Pass<'a> {
    gate: &'a Gate,
}

impl Future for Pass<'_> {
    type Output = &'static str;

    fn poll(self: Pin<&mut Self>, _: &mut Context<'_>) -> Poll<&'static str> {
        let left = self.gate.closed_for.get();
        if left == 0 {
            return Poll::Ready("passed");
        }
        self.gate.closed_for.set(left - 1);
        Poll::Pending
    }
}

fn main() {
    let gate = Gate { closed_for: Cell::new(9) };
    block_on(async move {
        println!("{:?}", gate.limit(2, gate.pass()).await);
        let mut buffer = [0u8; 3];
        println!("{:?}", gate.limit(1, gate.fill(&mut buffer)).await);
        println!("{:?}", gate.limit(8, gate.fill(&mut buffer)).await);
        println!("{buffer:?} {:?}", gate.limit(0, gate.pass()).await);
    });
}
