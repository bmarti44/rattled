// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

use std::cell::Cell;
use std::marker::PhantomPinned;
use std::mem;
use std::pin::{Pin, pin};

struct Node {
    text: String,
    count: u8,
    address: Cell<*const String>,
    _pinned: PhantomPinned,
}

impl Node {
    fn register(self: Pin<&mut Self>) {}
    fn register_shared(self: Pin<&Self>) {}
    fn writes_a_field(mut self: Pin<&mut Self>) {
        self.count = 1;
    }
    fn adds_to_a_field(mut self: Pin<&mut Self>) {
        self.count += 1;
    }
    fn lends_a_field(mut self: Pin<&mut Self>) -> &mut String {
        unsafe { &mut *(&raw mut self.text) }
    }
    fn takes_a_field(mut self: Pin<&mut Self>) -> String {
        mem::take(&mut self.text)
    }
    fn calls_a_method(mut self: Pin<&mut Self>) {
        self.text.push('a');
    }
    fn matches(self: Pin<&mut Self>) {
        let Node { text, .. } = self.get_mut();
        text.clear();
    }
    fn captures(mut self: Pin<&mut Self>) {
        let mut change = || self.text.clear();
        change();
    }
    fn reads(self: Pin<&mut Self>) -> usize {
        self.address.set(&self.text);
        self.text.len() + self.count as usize
    }
}

fn of_an_option(slot: Pin<&mut Option<Node>>) {
    match slot.get_mut() {
        Some(node) => node.text.clear(),
        None => {}
    }
}

fn of_a_tuple(mut pair: Pin<&mut (String, PhantomPinned)>) {
    pair.0.clear();
}

fn of_a_box(mut node: Pin<Box<Node>>) {
    node.count = 2;
    node.text.clear();
    node.as_mut().text.clear();
}

fn a_variable(mut node: Node) {
    node.register();
    node.text.clear();
}

fn a_variable_that_is_assigned(mut node: Node) {
    node.register();
    node.count = 1;
}

fn a_variable_in_a_loop(mut node: Node) {
    loop {
        node.count += 1;
        node.register_shared();
    }
}

fn a_variable_on_one_way(mut node: Node, is_ready: bool) {
    if is_ready {
        node.register();
    }
    node.count = 1;
}

fn a_variable_set_again(mut node: Node, other: Node) {
    node.register();
    node = other;
    node.count = 1;
    node.register();
    node.text = String::new();
}

struct Holder {
    node: Node,
}

fn a_field(mut holder: Holder) {
    holder.node.register();
    holder.node.text.clear();
}

fn a_field_of_a_pinned(mut holder: Pin<&mut Holder>) {
    holder.node.register();
    holder.node.register_shared();
}

fn of_an_element(mut all: Pin<&mut [Node; 2]>) {
    all[0].count = 1;
}

fn of_an_element_of_a_slice(mut all: Pin<&mut [Node]>) {
    all[0].count = 1;
}

fn a_temporary(node: Node) {
    let mut node = pin!(node);
    node.as_mut().register();
    node.text.clear();
}

fn main() {}
