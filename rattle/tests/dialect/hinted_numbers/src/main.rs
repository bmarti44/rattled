// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// A bound with a type parameter decides a number, also one that names the parameter only by way of an associated type.
// Without one, the program has to say which number it means.

#[derive(Clone, Copy)]
struct P;

#[derive(Clone, Copy)]
struct W<T>(T);

trait Wrap {
    type Out;
    fn wrap(self) -> Self::Out;
}

impl<T> Wrap for W<T> {
    type Out = W<W<T>>;
    fn wrap(self) -> W<W<T>> {
        W(self)
    }
}

impl From<P> for u64 {
    fn from(_: P) -> u64 {
        64
    }
}

impl From<P> for i32 {
    fn from(_: P) -> i32 {
        32
    }
}

impl<T> From<W<T>> for u64 {
    fn from(_: W<T>) -> u64 {
        64
    }
}

impl<T> From<W<T>> for i32 {
    fn from(_: W<T>) -> i32 {
        32
    }
}

fn or<T: Into<X>, X>(it: T, _other: X) -> X {
    it.into()
}

fn method<T>(it: T)
where
    W<T>: Into<u64>,
{
    let mut number = 1;
    print!("{number} ");
    number = W(it).into();
    println!("{number}");
}

fn function<T>(it: T)
where
    W<T>: Into<u64>,
{
    println!("{}", or(W(it), 1));
}

fn projection<T: Copy>(it: T)
where
    <W<T> as Wrap>::Out: Into<u64>,
{
    println!("{} {}", or(W(W(it)), 1), or(W(it).wrap(), 1));
}

fn written<T>(_it: T)
where
    P: Into<u64>,
{
    let number: u64 = P.into();
    println!("{number} {} {}", or(P, 1u64), or(P, 1i32));
}

fn unbounded() {
    println!("{} {}", or(P, 1), or(W(1u8), 1));
}

fn main() {
    method(1u8);
    function(1u8);
    projection(1u8);
    written(1u8);
    unbounded();
}
