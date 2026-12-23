// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A derived `clone` copies, and a derived `partial_cmp` calls `cmp`, if `Copy` or `Ord` is derived in the
//! same attribute or an earlier one.

use std::cmp::Ordering;

/// Its orders differ, and so do its copy and its clone.
#[derive(Copy, PartialEq, Eq)]
struct Odd(u8);

impl Clone for Odd {
    fn clone(&self) -> Odd {
        Odd(self.0 + 1)
    }
}

impl PartialOrd for Odd {
    fn partial_cmp(&self, _other: &Odd) -> Option<Ordering> {
        None
    }
}

impl Ord for Odd {
    fn cmp(&self, _other: &Odd) -> Ordering {
        Ordering::Equal
    }
}

#[derive(PartialOrd, Clone, PartialEq, Eq, Ord, Copy)]
struct Together(Odd);

#[derive(Copy, Eq, Ord)]
#[derive(Clone, PartialEq, PartialOrd)]
struct Later(Odd);

#[derive(Clone, PartialEq, Eq, PartialOrd)]
struct Written(Odd);

impl Copy for Written {}

impl Ord for Written {
    fn cmp(&self, _other: &Written) -> Ordering {
        Ordering::Equal
    }
}

fn read<T: Clone + PartialOrd>(value: T, number: fn(&T) -> u8) -> (u8, Option<Ordering>) {
    (number(&value.clone()), value.partial_cmp(&value))
}

fn main() {
    let equal = Some(Ordering::Equal);
    assert_eq!(read(Together(Odd(1)), |it| it.0.0), (1, equal));
    assert_eq!(read(Later(Odd(1)), |it| it.0.0), (1, equal));
    assert_eq!(read(Written(Odd(1)), |it| it.0.0), (2, None));
}
