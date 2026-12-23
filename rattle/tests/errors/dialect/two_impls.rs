// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A call that gives text or a reference to text, as an argument that Rust takes for one of them. Both look
//! the same here, so neither is picked.

use std::borrow::Borrow;
use std::fmt::Debug;

struct Two;

impl AsRef<str> for Two {
    fn as_ref(&self) -> &str {
        "unsized"
    }
}

impl AsRef<&'static str> for Two {
    fn as_ref(&self) -> &&'static str {
        &"sized"
    }
}

impl AsRef<[u8]> for Two {
    fn as_ref(&self) -> &[u8] {
        b"unsized"
    }
}

impl AsRef<&'static [u8]> for Two {
    fn as_ref(&self) -> &&'static [u8] {
        &(b"sized" as &[u8])
    }
}

impl Borrow<str> for Two {
    fn borrow(&self) -> &str {
        "unsized"
    }
}

impl Borrow<&'static str> for Two {
    fn borrow(&self) -> &&'static str {
        &"sized"
    }
}

fn same<P: PartialEq + ?Sized>(one: &P, other: &P) -> bool {
    one == other
}

fn second<P: Debug + ?Sized>(_: &P, other: &P) -> String {
    format!("{other:?}")
}

fn picks(text: &'static str, bytes: &'static [u8]) {
    bytes.cmp(Two.as_ref());
    Ord::cmp(bytes, Two.as_ref());
    same(text, Two.as_ref());
    second(text, Two.as_ref());
    second(text, Two.borrow());
}

fn told(text: &'static str, bytes: &'static [u8]) {
    let other: &[u8] = Two.as_ref();
    bytes.cmp(other);
    let other: &str = Two.as_ref();
    same(text, other);
    second(text, <Two as Borrow<str>>::borrow(&Two));
}
