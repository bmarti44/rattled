// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! The large values of a project that nothing changes once they are there: the texts of a folder, and the homes of a module's items.
//! A question names each by its sum, and the value itself goes into the new project.
//!
//! Both have a derived `Hash`, and below them are only texts, numbers, ranges and lists of these. So the sum takes in every field,
//! and nothing that a process gives out, like an address. None of them can change from within: a cell, a lock or an atomic has no
//! `Hash`, so the derived one wouldn't compile.

use std::hash::Hash;
use std::hash::Hasher;
use std::ops::Deref;
use std::sync::OnceLock;

use antt_text::hash::Digest;

use crate::check::question::sum::sum;

/// It lends its value only to be read. So the sum, which is made when it is first asked for, stays the value's.
pub(crate) struct Fixed<T> {
    value: T,
    sum: OnceLock<Digest>,
}

impl<T: Hash> Fixed<T> {
    pub(super) fn sum(&self) -> Digest {
        *self.sum.get_or_init(|| sum(&self.value))
    }
}

impl<T> From<T> for Fixed<T> {
    fn from(value: T) -> Fixed<T> {
        let sum = OnceLock::new();
        Fixed { value, sum }
    }
}

impl<T> Deref for Fixed<T> {
    type Target = T;

    fn deref(&self) -> &T {
        &self.value
    }
}

impl<T: Hash> Hash for Fixed<T> {
    fn hash<H: Hasher>(&self, state: &mut H) {
        self.sum().hash(state);
    }
}

/// Whether somebody has asked for a sum makes no difference.
impl<T: PartialEq> PartialEq for Fixed<T> {
    fn eq(&self, other: &Fixed<T>) -> bool {
        self.value == other.value
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn two_are_the_same_whether_or_not_their_sums_were_asked_for() {
        let [one, same, other] = ["text", "text", "test"].map(|it| Fixed::from(it.to_string()));
        assert!(one.sum() == sum(&"text".to_string()) && one.sum() != other.sum());
        assert!(one == same && one != other && same.sum() == one.sum());
    }
}
