// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// What a derived `partial_cmp` calls. `Turned`'s `cmp` is the reverse of its `partial_cmp`.

use std::cmp::Ordering;

#[derive(PartialEq, Eq)]
struct Turned(u8);

impl PartialOrd for Turned {
    fn partial_cmp(&self, other: &Self) -> Option<Ordering> {
        self.0.partial_cmp(&other.0)
    }
}

impl Ord for Turned {
    fn cmp(&self, other: &Self) -> Ordering {
        other.0.cmp(&self.0)
    }
}

#[derive(PartialEq, Eq, PartialOrd, Ord)]
struct Together(Turned);

#[derive(PartialEq, Eq, PartialOrd, Ord)]
enum Choice {
    One(Turned),
}

#[derive(PartialEq, Eq, Ord)]
#[derive(PartialOrd)]
struct OrdEarlier(Turned);

#[derive(PartialEq, Eq, PartialOrd, Ord)]
struct Generic<T>(T);

#[derive(PartialEq, Eq, PartialOrd)]
struct WrittenOrd(Turned);

impl Ord for WrittenOrd {
    fn cmp(&self, other: &Self) -> Ordering {
        self.0.cmp(&other.0)
    }
}

fn main() {
    println!("{:?}", Together(Turned(1)).partial_cmp(&Together(Turned(2))));
    println!("{:?}", Choice::One(Turned(1)).partial_cmp(&Choice::One(Turned(2))));
    println!("{:?}", OrdEarlier(Turned(1)).partial_cmp(&OrdEarlier(Turned(2))));
    println!("{:?}", Generic(Turned(1)).partial_cmp(&Generic(Turned(2))));
    println!("{:?}", WrittenOrd(Turned(1)).partial_cmp(&WrittenOrd(Turned(2))));
    println!("{:?}", Together(Turned(1)).cmp(&Together(Turned(2))));
}
