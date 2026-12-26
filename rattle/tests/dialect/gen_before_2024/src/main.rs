// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! `gen` is a name before the edition of 2024.

mod gen;
mod raw;

#[derive(Debug)]
struct Age {
    gen: u8,
    #[cfg(any())]
    other: Missing,
}

trait Source {
    fn gen(&self) -> u8;
}

impl Source for i32 {
    #[inline]
    fn gen(&self) -> u8 {
        4
    }
}

macro_rules! kind_of {
    ($name:ident) => { "name" };
    ($other:tt) => { "token" };
}

macro_rules! is_gen {
    (gen) => { true };
    ($other:tt) => { false };
}

macro_rules! gen {
    ($gen:expr) => {
        $gen + 1
    };
}

macro_rules! getter {
    ($name:ident) => {
        fn $name(gen: u8) -> u8 {
            gen + 2
        }
    };
}

getter!(general);

fn main() {
    let gen = gen::gen(8) + 1;
    assert_eq!(gen, 5);
    assert_eq!(1.gen(), 4);
    assert_eq!(general(1), 3);
    assert_eq!(raw::number(), 6);

    let age = Age { gen };
    assert_eq!(format!("{age:?} {gen} {}", age.gen), "Age { gen: 5 } 5 5");
    assert_eq!(format!("{gen}", gen = 7), "7");
    assert_eq!(format!("{:gen$}", 1, gen = 3), "  1");

    assert_eq!(gen!(gen), 6);
    assert_eq!((kind_of!(gen), kind_of!(+)), ("name", "token"));
    assert!(is_gen!(gen) && !is_gen!(general));
    assert_eq!(stringify!(gen(x).gen), "gen(x).gen");
    assert_eq!((gen, column!()), (5, 22));
}
