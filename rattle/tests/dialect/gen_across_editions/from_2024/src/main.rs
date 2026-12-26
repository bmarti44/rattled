// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! `r#gen` in this crate of 2024 is the `gen` of a crate of 2021.

use older::Source;

mod r#gen {
    pub struct r#gen;

    pub fn path() -> &'static str {
        module_path!()
    }
}

trait Every {
    fn r#gen(&self) -> u8;
}

impl<T> Every for T {
    fn r#gen(&self) -> u8 {
        2
    }
}

struct Inner;

impl Inner {
    fn r#gen(&self) -> &'static str {
        "inner"
    }
}

struct Seven;

impl Source for Seven {
    fn r#gen(&self) -> u8 {
        7
    }
}

older::define!(kind);

fn main() {
    assert_eq!(older::Plain.r#gen(), 1);
    assert_eq!(older::Around(Inner).r#gen(), "outer");
    assert_eq!(older::Around(Inner).0.r#gen(), "inner");
    assert_eq!(older::r#gen(), 3);
    assert_eq!((Source::r#gen(&Seven), Seven.twice()), (7, 14));
    assert_eq!(older::call!(older::Plain), 1);
    assert_eq!(older::from_raw(), (11, 2, 3));

    // A keyword of this crate matches the name in the rules, and `r#gen` doesn't.
    assert_eq!((older::kind_of!(gen 5), older::kind_of!(r#gen 5)), (6, 7));
    assert_eq!((kind!(gen), kind!(r#gen)), ("gen", "other"));

    assert!(r#gen::path().ends_with("::r#gen"));
    assert!(std::any::type_name::<r#gen::r#gen>().ends_with("::gen::gen"));
}
