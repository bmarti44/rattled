// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// An iterator's extremes compare with the functions that Rust's call, in its order, and drop what loses as early.

use std::cmp::Ordering;

/// It compares by its key, so two with another name can be equal.
#[derive(Debug, PartialEq, Eq)]
struct Loud(u8, char);

impl PartialOrd for Loud {
    fn partial_cmp(&self, other: &Self) -> Option<Ordering> {
        print!("partial_cmp {}{} ", self.1, other.1);
        Some(self.0.cmp(&other.0))
    }
}

impl Ord for Loud {
    fn cmp(&self, other: &Self) -> Ordering {
        print!("cmp {}{} ", self.1, other.1);
        self.0.cmp(&other.0)
    }
}

impl Drop for Loud {
    fn drop(&mut self) {
        print!("drop {} ", self.1);
    }
}

/// `a` and `d` are the least, and `b` and `c` the greatest.
fn all() -> impl Iterator<Item = Loud> {
    [Loud(1, 'a'), Loud(2, 'b'), Loud(2, 'c'), Loud(1, 'd')].into_iter()
}

fn key(item: &Loud) -> Loud {
    print!("key {} ", item.1);
    Loud(item.0, item.1.to_ascii_uppercase())
}

/// A function that owns a `Loud`, so that its drop shows.
fn owned(name: char) -> impl FnMut(&u8) -> u8 {
    let held = Loud(0, name);
    move |item| *item + key(&held).0
}

fn owning(len: u8, name: char) -> impl Iterator<Item = u8> {
    let mut held = owned(name);
    (0..len).map(move |item| held(&item))
}

fn main() {
    println!("{:?}", all().min());
    println!("{:?}", all().max());
    println!("{:?}", all().min_by_key(key));
    println!("{:?}", all().max_by_key(key));
    println!("{:?}", all().min_by(|one, other| one.cmp(other)));
    println!("{:?}", all().max_by(|one, other| one.cmp(other)));
    println!("{:?}", all().map(|it| (it, 0)).min());
    println!("{:?} {:?}", all().take(1).max(), all().take(0).min());

    for len in [0, 2] {
        println!("{:?}", owning(len, 'i').min_by_key(owned('f')));
        println!("{:?}", owning(len, 'i').max_by_key(owned('f')));
        println!("{:?}", owning(len, 'i').max());
    }

    println!("{:?}", Loud(1, 'a').min(Loud(1, 'b')));
    println!("{:?}", Loud(1, 'a').max(Loud(1, 'b')));
    println!("{:?}", std::cmp::min(Loud(2, 'a'), Loud(1, 'b')));
    println!("{:?}", std::cmp::max(Loud(2, 'a'), Loud(1, 'b')));
    println!("{:?}", Loud(1, 'a').clamp(Loud(1, 'b'), Loud(1, 'c')));
}
