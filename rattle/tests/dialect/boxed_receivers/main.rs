// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! The arguments of a method that changes a part of a box can read the box, in any form.

#![allow(unproved_code)]

use std::ops::AddAssign;

struct Inner {
    items: Vec<usize>,
    name: String,
    count: usize,
}

struct Outer {
    inner: Box<Inner>,
    size: usize,
}

#[derive(Clone, Copy, Debug)]
struct Length(usize);

impl AddAssign for Length {
    fn add_assign(&mut self, other: Length) {
        self.0 += other.0;
    }
}

fn inner() -> Box<Inner> {
    Box::new(Inner { items: vec![7], name: String::from("ab"), count: 0 })
}

impl Outer {
    fn add(&mut self) {
        self.inner.items.push(if self.inner.items.is_empty() { 1 } else { self.inner.items.len() });
    }
}

fn branches(b: &mut Box<Inner>) {
    b.items.push(if b.items.is_empty() { 1 } else { 2 });
    b.items.push(b.items.len() + b.items.iter().sum::<usize>());
    b.items.push(match b.name.len() {
        2 => b.items[0],
        _ => b.count,
    });
    b.name.push_str(if b.count == 0 && b.items.len() > 1 { "c" } else { "d" });
    b.name.push_str({
        let length = b.name.len();
        if length == 3 && !b.items.is_empty() { "e" } else { "f" }
    });
}

/// Another part of the box can change meanwhile, and a call may leave the function.
fn beside(b: &mut Box<Inner>, leaves: bool) -> usize {
    b.items.push({
        b.name.push('g');
        b.count += 1;
        b.items.len() + b.name.len()
    });
    b.items.push(if leaves { return b.items.len() } else { b.count });
    b.items.insert(b.items.len() - 1, b.items.len());
    0
}

fn in_a_struct(mut outer: Outer) -> Outer {
    outer.inner.items.push(if outer.inner.count == 0 { outer.inner.items.len() + outer.size } else { 0 });
    outer.inner.items.push(outer.inner.items.len() + outer.inner.name.len() + outer.size);
    outer.add();
    outer
}

fn whole() {
    let mut list = Box::new(vec![1usize]);
    list.push(if list.len() == 1 { list.len() + list[0] } else { 0 });
    let mut length = Box::new(Length(1));
    *length += if length.0 < 3 { Length(length.0 + 1) } else { Length(9) };
    let mut texts = vec![Box::new(String::from("h"))];
    for text in &mut texts {
        text.push_str(if text.is_empty() || text.starts_with('h') { "i" } else { "j" });
    }
    println!("{list:?} {length:?} {texts:?}");
}

fn main() {
    let mut b = inner();
    branches(&mut b);
    println!("{:?} {}", b.items, b.name);
    println!("{} {}", beside(&mut b, false), beside(&mut b, true));
    println!("{:?} {} {}", b.items, b.name, b.count);
    let outer = in_a_struct(Outer { inner: b, size: 100 });
    println!("{:?} {}", outer.inner.items, outer.size);
    whole();
}
