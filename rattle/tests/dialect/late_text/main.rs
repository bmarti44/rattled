// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Text or a slice in a later branch or element turns any earlier reference that leads to one into it.

#![allow(unproved_code)]

use std::ops::Deref;
use std::rc::Rc;
use std::sync::Arc;

struct Label(String);

impl Deref for Label {
    type Target = String;

    fn deref(&self) -> &String {
        println!("deref");
        &self.0
    }
}

fn text(is_first: bool) {
    let (counted, boxed) = (Rc::new(String::from("counted")), Box::new(String::from("boxed")));
    let (label, short) = (Label(String::from("label")), "short");
    println!("{}", if is_first { &counted } else { "else" });
    println!("{}", if is_first { &boxed } else { "else" });
    println!("{}", if is_first { &label } else { "else" });
    println!("{}", if is_first { &short } else { "else" });
    println!("{:?} {:?}", [&counted, "a"], vec![&short, "b"]);

    let deep = Arc::new(Box::new(String::from("deep")));
    let chosen = match counted.len() {
        0 => &deep,
        7 if is_first => &deep,
        _ => "last",
    };
    println!("{chosen}");
}

fn mutable(is_first: bool) {
    let mut name = String::from("name");
    let lent = &mut name;
    println!("{}", if is_first { lent } else { "else" });

    let (mut first, mut second) = (vec![1u8, 2], [3u8, 4, 5]);
    let chosen = if is_first { &mut first } else { &mut second[1..] };
    chosen[0] = 9;
    println!("{first:?} {second:?}");
}

fn slices(is_first: bool) {
    let counted = Rc::new(vec![1u8, 2]);
    println!("{:?}", if is_first { &counted } else { &[3u8][..] });
    println!("{:?}", [&counted, &[4u8, 5, 6][1..]]);
}

/// The first type stays where the later one coerces to it.
fn stays(is_first: bool) {
    let (plain, counted) = (String::from("plain"), Rc::new(String::from("counted")));
    let chosen = if is_first { &plain } else { &counted };
    println!("{} {}", chosen.capacity() >= 5, chosen);
}

fn main() {
    for is_first in [true, false] {
        text(is_first);
        mutable(is_first);
        slices(is_first);
        stays(is_first);
    }
}
