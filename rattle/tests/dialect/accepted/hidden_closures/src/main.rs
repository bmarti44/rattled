// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A returned closure or future lives as long as what it holds and gives, whatever its function's generics are.

use std::future::Future;
use std::task::{Context, Poll, Waker};

fn stay<T: 'static>(it: T) -> T {
    it
}

fn constant<'a>(_: &'a u8) -> impl Fn() -> u8 + 'static {
    || 1
}

fn same<T>() -> impl Fn(T) -> T + 'static {
    |it| it
}

fn readers<'a>(all: &'a [u8]) -> impl Iterator<Item = impl Fn() -> u8 + 'a> + 'a {
    all.iter().map(|it| move || *it)
}

fn makers<'a>(_: &'a u8) -> impl Iterator<Item = impl Fn() -> u8 + 'static> + 'static {
    [2u8, 3].into_iter().map(|it| move || it)
}

/// A function that gets a reference to a closure, beside one that may outlive it.
struct Pair<C, F>(C, F);

trait Call<'x> {
    fn call<'s>(&'s self, x: &'x u8) -> &'s u8;
}

impl<'x, C, F: for<'r> Fn(&'r C, &'x u8) -> &'r u8> Call<'x> for Pair<C, F> {
    fn call<'s>(&'s self, x: &'x u8) -> &'s u8 {
        (self.1)(&self.0, x)
    }
}

fn pair<'x, C, F: for<'r> Fn(&'r C, &'x u8) -> &'r u8>(kept: C, reads: F) -> Pair<C, F> {
    Pair(kept, reads)
}

fn ignores<'x>(_: &'x u8) -> impl Call<'x> + 'static {
    pair(|| {}, |_, _: &'x u8| &4)
}

async fn read(it: &u8) -> u8 {
    *it
}

fn soon<'a>(_: &'a u8) -> impl Future<Output = u8> + 'static {
    async { read(&5).await }
}

fn poll<F: Future>(future: F) -> Option<F::Output> {
    let mut future = Box::pin(future);
    match future.as_mut().poll(&mut Context::from_waker(Waker::noop())) {
        Poll::Ready(it) => Some(it),
        Poll::Pending => None,
    }
}

trait Source {
    type Item;
}

impl<'a> Source for &'a u8 {
    type Item = u8;
}

fn given_back<T: Source>() -> impl Fn(T::Item) -> T::Item + 'static {
    stay(|it: T::Item| it)
}

fn made<T: Source>(make: fn() -> T::Item) -> impl Fn() -> T::Item + 'static
where
    T::Item: 'static,
{
    stay(move || make())
}

fn main() {
    let kept = {
        let local = 6;
        assert!(readers(&[7, 8]).map(|it| it()).eq([7, 8]));
        assert!(poll(read(&local)) == Some(6));
        (stay(constant(&local)), makers(&local), ignores(&1), soon(&local))
    };
    assert!(kept.0() == 1);
    assert!(stay(kept.1).map(|it| it()).eq([2, 3]));
    assert!(*stay(kept.2).call(&9) == 4);
    assert!(poll(stay(kept.3)) == Some(5));
    assert!(same::<u8>()(10) == 10);
    assert!(given_back::<&u8>()(11) == 11);
    assert!(made::<&u8>(|| 12)() == 12);
}
