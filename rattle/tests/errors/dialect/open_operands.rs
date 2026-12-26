// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Rust accepts these. There, the literal in a `Cow` is an `i32`, and `pick` runs at a `u8`. The last one is what random
// test 562 of seed 362005 found, of `comparisons`: its list holds a `&[i32; 1]`, which has no impl here for a `&[i32]`.

use std::borrow::Cow;
use std::ops::Deref;

#[derive(Clone, Copy)]
struct G<T>(T);

impl<T, U> PartialEq<G<U>> for G<T> {
    fn eq(&self, _: &G<U>) -> bool {
        size_of::<T>() == size_of::<U>()
    }
}

struct W(Q);

#[derive(PartialEq, PartialOrd)]
struct Q(u8);

impl Deref for W {
    type Target = Q;
    fn deref(&self) -> &Q {
        &self.0
    }
}

fn pick<T>(x: &T) -> &T {
    x
}

fn of_a_literal() {
    let known: Cow<[G<u8>]> = Cow::Owned(vec![G(1)]);
    let open: Cow<[_]> = Cow::Owned(vec![G(1)]);
    println!("{}", known == open);
}

fn of_a_later_argument(q: Q, w: W) {
    let is_less = |x, y| x < y;
    println!("{}", is_less(&q, pick(&w)));
}

fn of_a_later_element() {
    let slices = &mut [&[1, 2][..]][..];
    let mut arrays = Vec::new();
    println!("{}", arrays == slices);
    arrays = vec![&[1]];
    println!("{}", arrays.len());
}

fn of_a_pointer_in_a_closure(shared: std::sync::Arc<std::path::Path>, path: &std::path::Path) {
    let is_less = |a, b| a < b;
    println!("{}", is_less(shared, std::sync::Arc::from(path)));
}

fn of_a_pointer_to_an_array(shared: std::sync::Arc<[u8]>) {
    let array = std::sync::Arc::new([1u8]);
    println!("{}", shared < array);
}

// A `Box<str>` equals a `Box<L>` too, so nothing but the last line says what `x` is, and in Rust it's a `Box<str>`.

struct L(String);

impl Deref for L {
    type Target = str;
    fn deref(&self) -> &str {
        &self.0
    }
}

impl From<&str> for Box<L> {
    fn from(text: &str) -> Self {
        Box::new(L(text.into()))
    }
}

impl Default for L {
    fn default() -> Self {
        L(String::new())
    }
}

impl PartialEq for L {
    fn eq(&self, _: &L) -> bool {
        true
    }
}

impl PartialEq<Box<L>> for Box<str> {
    fn eq(&self, _: &Box<L>) -> bool {
        false
    }
}

fn takes(_: &str) {}

fn of_a_later_coercion(l: Box<L>) {
    let x = Box::from("a");
    println!("{}", x == l);
    takes(&x);
}

fn of_an_empty_pointer(l: Box<L>) {
    let x = Box::default();
    println!("{}", x == l);
    takes(&x);
}

// In Rust, just one impl fits each of these.

struct N;

impl PartialEq<std::sync::Arc<str>> for N {
    fn eq(&self, _: &std::sync::Arc<str>) -> bool {
        true
    }
}

impl PartialEq<N> for std::rc::Rc<str> {
    fn eq(&self, _: &N) -> bool {
        true
    }
}

fn of_one_impl(n: N, text: Box<str>) {
    println!("{}", Box::from("a") == text);
    println!("{}", n == std::sync::Arc::from("a"));
    println!("{}", std::rc::Rc::from("a") == n);
}

// These are fine.

fn written(q: Q, w: W) {
    let known: Cow<[G<u8>]> = Cow::Owned(vec![G(1)]);
    let open: Cow<[_]> = Cow::Owned(vec![G(1i32)]);
    println!("{}", known == open);

    let is_less = |x: &Q, y: &Q| x < y;
    println!("{}", is_less(&q, pick(&w)));
}

fn of_a_written_pointer(l: Box<L>, n: N) {
    let x = Box::<str>::from("a");
    println!("{}", x == l);
    takes(&x);
    println!("{} {}", n == std::sync::Arc::<str>::from("a"), std::rc::Rc::<str>::from("a") == n);
}

fn main() {}
