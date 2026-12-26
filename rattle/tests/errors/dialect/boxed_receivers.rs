// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! While a method's `&mut` of a part of a box waits for its call, its arguments can read the box and no more.

use std::cell::RefCell;

struct Inner {
    items: Vec<usize>,
    name: String,
}

struct Outer {
    inner: Box<Inner>,
}

impl Inner {
    fn with(&mut self, _: &[usize]) {}
}

fn count(_: Box<Inner>) -> usize {
    0
}

fn writes(b: &mut Box<Inner>) {
    b.items.push({
        b.items.clear();
        1
    });
}

fn replaces(b: &mut Box<Inner>) {
    b.items.push({
        *b = Box::new(Inner { items: Vec::new(), name: String::new() });
        b.items.len()
    });
}

fn moves(mut b: Box<Inner>) {
    b.items.push(count(b));
}

fn drops(mut b: Box<Inner>, is_one: bool) {
    b.items.push(if is_one {
        drop(b);
        1
    } else {
        b.items.len()
    });
}

fn keeps(b: &mut Box<Inner>) {
    b.with(&b.items);
}

fn keeps_in_a_branch(b: &mut Box<Inner>, is_one: bool) {
    let none = [];
    b.with(if is_one && b.name.is_empty() { &b.items } else { &none });
}

fn writes_in_a_loop(b: &mut Box<Inner>) {
    b.items.push({
        for number in 0..3 {
            b.items.push(number);
        }
        b.name.len()
    });
}

fn writes_through_two(mut b: Box<Outer>) {
    b.inner.items.push({
        b.inner.items.pop();
        b.inner.name.len()
    });
}

fn replaces_the_inner(mut b: Box<Outer>, is_one: bool) {
    b.inner.items.push({
        if is_one {
            b.inner = Box::new(Inner { items: Vec::new(), name: String::new() });
        }
        b.inner.items.len()
    });
}

fn writes_a_whole_list(mut list: Box<Vec<usize>>) {
    list.push({
        list.clear();
        list.len()
    });
}

/// Only a box is known to lend its parts apart.
fn of_a_cell(cell: &RefCell<Inner>) {
    let mut inner = cell.borrow_mut();
    inner.items.push(if inner.items.is_empty() { 1 } else { 2 });
}

fn main() {}
