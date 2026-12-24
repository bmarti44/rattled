// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Nor can a header give a `?Sized` parameter, or a trait's `Self`, to a type, an impl or a trait that needs
//! a size.

use std::marker::PhantomData;

struct Kind<T>(PhantomData<T>);

struct Open<T: ?Sized>(PhantomData<T>);

trait Asks {
    type Answer;
}

impl<T> Asks for Open<T> {
    type Answer = u8;
}

struct Asked<K: Asks>(K::Answer);

struct Field<P: ?Sized> {
    kind: Kind<P>,
}

fn by_type<P: ?Sized>(_kind: &Kind<P>) {}

fn by_impl<P: ?Sized>(_asked: &Asked<Open<P>>) {}

trait Makes {
    fn of_any(&self) -> Kind<Self> {
        loop {}
    }

    fn of_sized(&self) -> Kind<Self>
    where
        Self: Sized,
    {
        loop {}
    }
}

impl<P: ?Sized> Makes for P {}

trait Named {}

impl<P: ?Sized> Named for Kind<P> {}

trait With<T> {}

impl<P: ?Sized> With<P> for Open<P> {}

fn by_bound<P: ?Sized, U: With<P>>(_with: &U) {}

trait Pairs<A: ?Sized, B> {}

fn by_dyn<P: ?Sized>(_pairs: &dyn Pairs<P, P>) {}

trait Gives {
    fn give(&self) -> impl Asks;
}

/// This writes the type that the trait hides.
impl<P: ?Sized> Gives for Open<P> {
    fn give(&self) -> Open<P> {
        loop {}
    }
}

struct Held<P: ?Sized>(PhantomData<P>);

/// Each `Held` is dropped, also one of text.
impl<T> Drop for Held<T> {
    fn drop(&mut self) {}
}

struct Kept<P: ?Sized, Q>(PhantomData<P>, Q);

impl<A: ?Sized, B> Drop for Kept<A, B> {
    fn drop(&mut self) {}
}

/// Its `Self` has a size, as `Clone` needs one.
trait Copies: Clone {
    fn of_clone(self) -> Kind<Self>;
}

fn fine<P: ?Sized>(_open: &Open<P>, _kind: &Kind<&P>) {}

trait Takes<T: ?Sized> {}

impl<P: ?Sized> Takes<P> for Open<P> {}

fn takes<P: ?Sized, U: Takes<P>>(_with: &U, _pairs: &dyn Pairs<P, u8>) {}

trait Small: Sized {}

/// The bound gives `P` a size.
fn small<P: ?Sized + Small>(_value: &P) {}

fn main() {}
