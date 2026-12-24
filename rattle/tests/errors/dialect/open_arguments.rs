// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Rust passes these calls' open type on to `pick`, and an impl then decides that the argument is coerced. Here `T` is
// the argument's type, for which there is no impl. The result must not be coerced instead.

use std::ops::Deref;

struct W(u8);

impl Deref for W {
    type Target = u8;

    fn deref(&self) -> &u8 {
        &self.0
    }
}

fn pick<T>(x: &T) -> &T {
    x
}

trait Fits<T = Self> {
    fn fits(&self, other: &T);
}

impl Fits for u8 {
    fn fits(&self, _: &u8) {}
}

fn check<A: Fits<B>, B>(a: &A, b: &B) {
    a.fits(b)
}

fn of_the_library(w: &W) {
    let _ = PartialEq::eq(&5u8, pick(w));
}

fn of_a_trait(w: &W) {
    Fits::fits(&5u8, pick(w));
}

fn of_a_function(w: &W) {
    check(&5u8, pick(w));
}

// These are fine.

fn written(w: &W) {
    let _ = PartialEq::eq(&5u8, pick::<u8>(w));
    check(&5u8, pick::<u8>(w));
}

fn main() {}
