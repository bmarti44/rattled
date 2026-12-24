// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// In Rust, a bound without a type parameter decides no number: the impls come first, so each `1` here is an `i32`.

#[derive(Clone, Copy)]
struct P;

struct W<T>(T);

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

fn method()
where
    P: Into<u64>,
{
    let mut number = 1;
    println!("{number}");
    number = P.into();
    println!("{number}");
}

fn function()
where
    P: Into<u64>,
{
    println!("{}", or(P, 1));
}

fn beside_a_parameter<T>(_it: T)
where
    P: Into<u64>,
{
    println!("{}", or(P, 1));
}

fn known_argument()
where
    W<u8>: Into<u64>,
{
    println!("{}", or(W(1u8), 1));
}

fn other_way()
where
    u64: From<P>,
{
    println!("{}", or(P, 1));
}

// These are fine.

fn written()
where
    P: Into<u64>,
{
    println!("{} {}", or(P, 1u64), or(P, 1i32));
    let number: u64 = P.into();
    println!("{number}");
}

fn with_a_parameter<T>(it: T)
where
    W<T>: Into<u64>,
{
    println!("{}", or(W(it), 1));
}

fn main() {}
