// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

use std::{mem, ptr};

trait Show {
    fn show(&self) -> u8;
}

impl Show for u8 {
    fn show(&self) -> u8 {
        *self
    }
}

fn changes(mut one: Box<(u8, u8)>, mut other: Box<(u8, u8)>) {
    let (p, q) = (&raw mut one, &raw mut other);
    let mut f = || one.1 += 100;
    unsafe { ptr::swap(p, q) };
    f();
}

fn changes_in_an_inner_closure(mut one: Box<(u8, u8)>, mut other: Box<(u8, u8)>) {
    let (p, q) = (&raw mut one, &raw mut other);
    let mut f = || {
        let mut g = || one.1 += 100;
        g();
    };
    unsafe { ptr::swap(p, q) };
    f();
}

fn reads(mut one: Box<(u8, u8)>, mut other: Box<(u8, u8)>) -> u8 {
    let (p, q) = (&raw mut one, &raw mut other);
    let f = || one.1;
    unsafe { ptr::swap(p, q) };
    f()
}

fn reads_an_element(mut one: Box<[u8]>, mut other: Box<[u8]>) -> u8 {
    let (p, q) = (&raw mut one, &raw mut other);
    let f = || one[0];
    unsafe { ptr::swap(p, q) };
    f()
}

fn reads_text(mut one: Box<str>, mut other: Box<str>) -> usize {
    let (p, q) = (&raw mut one, &raw mut other);
    let f = || one.len();
    unsafe { ptr::swap(p, q) };
    f()
}

fn calls_a_dyn(mut one: Box<dyn Show>, mut other: Box<dyn Show>) -> u8 {
    let (p, q) = (&raw mut one, &raw mut other);
    let f = || one.show();
    unsafe { ptr::swap(p, q) };
    f()
}

struct Holder {
    boxed: Box<(u8, u8)>,
}

impl Holder {
    /// The box is behind a reference, so its caller may have made the pointer too.
    fn changes_a_field(&mut self, twin: &mut Holder) {
        let twin = unsafe { mem::transmute::<&mut Holder, &mut Holder>(twin) };
        let mut f = || self.boxed.1 += 100;
        mem::swap(&mut twin.boxed, &mut Box::new((1, 2)));
        f();
    }
}

struct Node {
    left: Box<(u8, u8)>,
}

/// The pointer leads to a box behind the one that is captured.
fn changes_an_inner_box(mut one: Box<Node>, mut other: Box<(u8, u8)>) {
    let (p, q) = (&raw mut one.left, &raw mut other);
    let mut f = || one.left.1 += 100;
    unsafe { ptr::swap(p, q) };
    f();
}

fn waits_with_an_inner_box(mut one: Box<Node>, mut other: Box<(u8, u8)>) {
    let (p, q) = (&raw mut one.left, &raw mut other);
    let _later = async { one.left.1 += 100 };
    unsafe { ptr::swap(p, q) };
}

fn changes_through_a_boxed_reference<'a>(mut one: Box<&'a mut u16>, mut other: &'a mut u16) {
    let (p, q) = (&raw mut *one, &raw mut other);
    let mut f = || **one += 200;
    unsafe { ptr::swap(p, q) };
    f();
}

fn waits(mut one: Box<(u8, u8)>, mut other: Box<(u8, u8)>) {
    let (p, q) = (&raw mut one, &raw mut other);
    let _later = async { one.1 += 100 };
    unsafe { ptr::swap(p, q) };
}

/// What the call reads after the closure isn't in it, though a closure is checked last.
fn with_later_arguments(mut one: Box<(u8, u8)>, mut other: Box<(u8, u8)>) -> u8 {
    let (p, q) = (&raw mut one, &raw mut other);
    let copied = after(|| one.1, one.clone(), p, q);
    copied + after(|| one.1, one == other, p, q)
}

fn after<A, B>(f: impl Fn() -> u8, _: A, p: *mut B, q: *mut B) -> u8 {
    unsafe { ptr::swap(p, q) };
    f()
}

fn main() {}
