// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Nor does an impl that needs a size cover a `?Sized` parameter in what a returned `impl Trait` hides.

use std::future::Future;
use std::marker::PhantomData;
use std::mem::needs_drop;
use std::ops::Deref;
use std::pin::Pin;
use std::task::{Context, Poll};

struct Tag<T: ?Sized>(PhantomData<T>);

impl<T> Deref for Tag<T> {
    type Target = bool;

    fn deref(&self) -> &bool {
        if needs_drop::<T>() { &true } else { &false }
    }
}

impl<T> Iterator for Tag<T> {
    type Item = bool;

    fn next(&mut self) -> Option<bool> {
        Some(needs_drop::<T>())
    }
}

impl<T> Future for Tag<T> {
    type Output = bool;

    fn poll(self: Pin<&mut Self>, _context: &mut Context<'_>) -> Poll<bool> {
        Poll::Ready(needs_drop::<T>())
    }
}

trait Asks {
    fn ask(&self) -> bool;
}

impl<T> Asks for Tag<T> {
    fn ask(&self) -> bool {
        needs_drop::<T>()
    }
}

fn by_star<P: ?Sized>(_value: &P) -> impl Deref<Target = bool> {
    Tag::<P>(PhantomData)
}

fn by_own_trait<P: ?Sized>(_value: &P) -> impl Asks {
    Tag::<P>(PhantomData)
}

fn by_iterator<P: ?Sized>(_value: &P) -> impl Iterator<Item = bool> {
    Tag::<P>(PhantomData)
}

fn by_future<P: ?Sized>(_value: &P) -> impl Future<Output = bool> {
    Tag::<P>(PhantomData)
}

async fn by_async<P: ?Sized>(_value: &P) -> (u8, impl Asks) {
    (1, Tag::<P>(PhantomData))
}

fn by_box<P: ?Sized>(_value: &P) -> Box<impl Asks> {
    Box::new(Tag::<P>(PhantomData))
}

fn tag<P: ?Sized>(_value: &P) -> Tag<P> {
    Tag(PhantomData)
}

fn by_other_function<P: ?Sized>(value: &P) -> Option<impl Asks> {
    Some(tag(value))
}

fn asked<A: Asks>(make: impl Fn() -> A) -> bool {
    make().ask()
}

fn by_closure<P: ?Sized>(value: &P) -> bool {
    asked(|| tag(value))
}

trait Makes {
    fn make(&self) -> impl Asks;
}

impl<P: ?Sized> Makes for Tag<P> {
    fn make(&self) -> impl Asks {
        Tag::<P>(PhantomData)
    }
}

trait With<T> {}

struct Unit;

impl<T> With<T> for Unit {}

fn by_argument<P: ?Sized>(_value: &P) -> impl With<P> {
    Unit
}

struct Open<T: ?Sized>(bool, PhantomData<T>);

impl<T: ?Sized> Deref for Open<T> {
    type Target = bool;

    fn deref(&self) -> &bool {
        &self.0
    }
}

impl<T: ?Sized> Iterator for Open<T> {
    type Item = bool;

    fn next(&mut self) -> Option<bool> {
        Some(self.0)
    }
}

impl<T: ?Sized> Future for Open<T> {
    type Output = bool;

    fn poll(self: Pin<&mut Self>, _context: &mut Context<'_>) -> Poll<bool> {
        Poll::Ready(self.0)
    }
}

impl<T: ?Sized> Asks for Open<T> {
    fn ask(&self) -> bool {
        self.0
    }
}

impl<P: ?Sized> Makes for Open<P> {
    fn make(&self) -> impl Asks {
        Open::<P>(true, PhantomData)
    }
}

fn fine_star<P: ?Sized>(_value: &P) -> impl Deref<Target = bool> {
    Open::<P>(true, PhantomData)
}

fn fine_iterator<P: ?Sized>(_value: &P) -> impl Iterator<Item = bool> {
    Open::<P>(true, PhantomData)
}

fn fine_future<P: ?Sized>(_value: &P) -> impl Future<Output = bool> {
    Open::<P>(true, PhantomData)
}

async fn fine_async<P: ?Sized>(_value: &P) -> (u8, impl Asks) {
    (1, Open::<P>(true, PhantomData))
}

fn fine_own_trait<P: ?Sized>(_value: &P) -> impl Asks {
    Open::<P>(true, PhantomData)
}

/// Both the other function and its hidden type take a `P` with no size.
fn fine_again<P: ?Sized>(value: &P) -> Box<impl Asks> {
    Box::new(fine_own_trait(value))
}

fn fine_pointer<P: ?Sized>(_value: &P) -> impl Asks {
    Tag::<Box<P>>(PhantomData)
}

fn main() {
    let words = [String::new()];
    println!("{} {}", *by_star(&words), fine_again(&words).ask());
}
