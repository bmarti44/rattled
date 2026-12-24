// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A range's end and the value of a `return` or a `break` are missing before what can't start one.

#![allow(unreachable_code, clippy::all)]

use std::ops::{BitOr, RangeFrom, RangeTo};

macro_rules! kind {
    ($_value:expr) => { "value" };
    ($_from:tt .. $_to:tt = $_value:tt) => { "assignment" };
    ($($_rest:tt)*) => { "tokens" };
}

fn returns_before_as(found: &mut u8) {
    *found = 1;
    let _never = return as u8;
}

fn breaks_before_as() -> u8 {
    let mut rounds = 0;
    loop {
        rounds += 1;
        let _never = break as u8;
    }
    rounds
}

fn starts_at_two(range: RangeFrom<u8>) -> bool {
    let RangeFrom { start: 2 } = range else { return false };
    true
}

struct Mark;

impl BitOr<Mark> for &RangeTo<()> {
    type Output = &'static str;

    fn bitor(self, _: Mark) -> &'static str {
        "range"
    }
}

impl BitOr<Mark> for &RangeTo<RangeTo<()>> {
    type Output = &'static str;

    fn bitor(self, _: Mark) -> &'static str {
        "range of ranges"
    }
}

impl BitOr<Mark> for () {
    type Output = ();

    fn bitor(self, _: Mark) {}
}

fn twice(f: &dyn Fn::(u8) -> u8) -> u8 {
    f(f(3))
}

fn main() {
    let mut found = 0;
    returns_before_as(&mut found);
    assert!(found == 1 && breaks_before_as() == 1);

    let range;
    let is_unit = { range = 2.. == () };
    assert!(is_unit && starts_at_two(range));
    let RangeFrom { start: 0 } = 0.. else { panic!() };

    assert!(kind!(a .. b = 1) == "assignment");
    assert!(kind!(a .. b == 1) == "value" && kind!(break as u8) == "value");
    assert!(kind!(return _) == "tokens");
    assert!(twice(&|x| x + 1) == 5);

    let whole = &(..{}) | Mark;
    let end = &(..({}) | Mark);
    assert!(whole == "range" && *end == ..());
    assert!(&(.. ..{}) | Mark == "range of ranges");
}
