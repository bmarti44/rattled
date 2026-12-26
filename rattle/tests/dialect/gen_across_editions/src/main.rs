// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! `gen` in this crate of 2021 is the `r#gen` of a crate of 2024.

use newer::Source;

mod gen {
    pub struct gen;

    pub fn path() -> &'static str {
        module_path!()
    }
}

trait Every {
    fn gen(&self) -> u8;
}

impl<T> Every for T {
    fn gen(&self) -> u8 {
        2
    }
}

struct Inner;

impl Inner {
    fn gen(&self) -> &'static str {
        "inner"
    }
}

struct Seven;

impl Source for Seven {
    fn gen(&self) -> u8 {
        7
    }
}

#[derive(Debug)]
struct Age {
    r#gen: u8,
}

fn main() {
    assert_eq!(newer::Plain.gen(), 1);
    assert_eq!(newer::Around(Inner).gen(), "outer");
    assert_eq!(newer::Around(Inner).0.r#gen(), "inner");
    assert_eq!((newer::gen(), newer::r#gen()), (3, 3));
    assert_eq!((Source::gen(&Seven), Seven.twice()), (7, 14));
    assert_eq!(newer::call!(newer::Plain), 1);
    assert_eq!((newer::kind_of!(gen 5), newer::kind_of!(r#gen 5)), (6, 7));

    let r#gen = 5;
    assert_eq!(gen, 5);
    assert_eq!(format!("{gen} {:?} {}", Age { gen }, stringify!(gen r#gen)), "5 Age { gen: 5 } gen r#gen");
    assert_eq!(format!("{gen}", r#gen = 6), "6");
    let first = [8, 9].map(|r#gen| gen + 1);
    assert_eq!(first, [9, 10]);

    assert!(gen::path().ends_with("::gen"));
    assert!(std::any::type_name::<gen::gen>().ends_with("::gen::gen"));
}
