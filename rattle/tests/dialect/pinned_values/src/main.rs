// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! What may still change behind a pin: a type that is `Unpin`, a field that isn't marked, a `Cell`, and all of the value.

#![allow(unproved_code)]

use std::cell::Cell;
use std::marker::PhantomPinned;
use std::pin::{Pin, pin};

#[derive(Debug)]
struct Counter {
    count: u8,
    text: String,
}

impl Counter {
    fn add(mut self: Pin<&mut Self>) {
        self.count += 1;
        self.text.push('a');
        self.get_mut().count += 1;
    }
}

struct Node {
    text: String,
    calls: Cell<u8>,
    _pinned: PhantomPinned,
}

impl Node {
    fn new(text: &str) -> Node {
        Node { text: String::from(text), calls: Cell::new(0), _pinned: PhantomPinned }
    }

    fn length(self: Pin<&mut Self>) -> usize {
        self.calls.set(self.calls.get() + 1);
        self.text.len()
    }

    fn as_ref_length(&self) -> usize {
        self.text.len()
    }

    fn rename(mut self: Pin<&mut Self>, text: &str) {
        let place = &raw mut self.text;
        unsafe { *place = String::from(text) };
    }
}

/// Its fields say which of them are pinned.
struct Marked {
    pin node: Node,
    count: u8,
}

impl Marked {
    fn step(mut self: Pin<&mut Self>) -> usize {
        self.count += 1;
        self.node.length() + self.count as usize
    }
}

/// Its parts are set before it is pinned.
struct Job {
    count: usize,
    name: String,
    _pinned: PhantomPinned,
}

impl Job {
    fn new() -> Job {
        Job { count: 0, name: String::new(), _pinned: PhantomPinned }
    }

    fn start(self: Pin<&mut Self>) -> usize {
        self.count * 10 + self.name.len()
    }
}

fn set_then_started(is_ready: bool) -> usize {
    let mut job = Job::new();
    job.count = 1;
    job.name.push('a');
    let mut sum = job.start();
    for turn in 2..4 {
        let mut job = Job::new();
        job.count = turn;
        sum += job.start();
    }
    let mut job = Job::new();
    if is_ready {
        return sum + job.start();
    }
    job.count = 5;
    job.name = String::from("five");
    sum += job.start();
    job = Job::new();
    job.count = 6;
    sum + job.start()
}

struct Tagged {
    pin anchor: PhantomPinned,
    tag: u8,
    text: Loud,
}

struct Loud(&'static str);

impl Drop for Loud {
    fn drop(&mut self) {
        print!("-{} ", self.0);
    }
}

fn tagged(tag: u8, text: &'static str) -> Tagged {
    Tagged { anchor: PhantomPinned, tag, text: Loud(text) }
}

/// Each element is a pinned value of its own. So its type's marks count, and it can be replaced.
fn of_an_array(mut all: Pin<&mut [Tagged; 2]>) {
    all[0].tag += 1;
    all[1] = tagged(5, "new element");
    println!("{} {}", all[0].tag, all[1].tag);
}

fn of_a_slice(mut all: Pin<&mut [Tagged]>) {
    all[1].tag += 1;
    all[0] = tagged(7, "new first");
    println!("{} {}", all[0].tag, all[1].tag);
}

fn of_a_marked_field(mut marked: Pin<&mut Marked>) -> usize {
    marked.node = Node::new("replaced");
    marked.node.as_ref_length()
}

fn main() {
    let mut counter = Counter { count: 0, text: String::new() };
    Pin::new(&mut counter).add();
    counter.count += 1;
    println!("{counter:?}");

    let mut node = pin!(Node::new("one"));
    print!("{} ", node.as_mut().length());
    node.as_mut().rename("second");
    print!("{} ", node.as_mut().length());
    node.set(Node::new("third"));
    println!("{} {}", node.as_mut().length(), node.calls.get());

    let mut boxed = Box::pin(Node::new("boxed"));
    boxed.as_mut().rename("in a box");
    println!("{} {}", boxed.as_mut().length(), boxed.text);

    let mut marked = pin!(Marked { node: Node::new("marked"), count: 0 });
    println!("{} {}", marked.as_mut().step(), marked.as_mut().step());

    // A variable can be pinned where it is, if only its unmarked fields are assigned.
    let mut marked = Marked { node: Node::new("in place"), count: 3 };
    print!("{} ", marked.step());
    marked.count = 7;
    print!("{} ", marked.step());
    marked.node = Node::new("other");
    print!("{} ", marked.step());
    println!("{}", of_a_marked_field(pin!(Marked { node: Node::new("last"), count: 0 })));

    let mut node = Node::new("in place");
    println!("{}", node.length() + node.length());
    node = Node::new("another");
    println!("{}", node.text);
    println!("{} {}", set_then_started(true), set_then_started(false));

    let mut all = pin!([tagged(1, "first"), tagged(2, "second")]);
    of_an_array(all.as_mut());
    of_a_slice(all.as_mut());
}
