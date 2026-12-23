// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: `gen` is a keyword, so the name is `r#gen`.

//! `gen` is a keyword here, as in the edition of 2024, and `r#gen` is a name.

mod r#gen;

#[derive(Debug)]
struct Age {
    r#gen: u8,
    #[cfg(any())]
    other: Missing,
}

trait Source {
    fn r#gen(&self) -> u8;
}

impl Source for i32 {
    fn r#gen(&self) -> u8 {
        4
    }
}

macro_rules! kind_of {
    (gen) => { "keyword" };
    ($name:ident) => { "name" };
    ($other:tt) => { "token" };
}

macro_rules! may_be_type {
    ($ty:ty) => { true };
    ($($other:tt)*) => { false };
}

macro_rules! r#gen {
    ($gen:expr) => {
        $gen + 1
    };
}

fn main() {
    let r#gen = r#gen::r#gen(8) + 1;
    assert_eq!(r#gen, 5);
    assert_eq!(1.r#gen(), 4);

    let age = Age { r#gen };
    assert_eq!(format!("{age:?} {gen} {}", age.r#gen), "Age { gen: 5 } 5 5");
    assert_eq!(format!("{gen}", r#gen = 7), "7");
    assert_eq!(format!("{:gen$}", 1, r#gen = 3), "  1");

    assert_eq!(r#gen!(r#gen), 6);
    assert_eq!((kind_of!(gen), kind_of!(r#gen), kind_of!(+)), ("keyword", "name", "token"));
    assert!(may_be_type!(r#gen));
    assert_eq!(stringify!(r#gen(x).r#gen), "r#gen(x).r#gen");
    assert_eq!((r#gen, column!()), (5, 24));
}
