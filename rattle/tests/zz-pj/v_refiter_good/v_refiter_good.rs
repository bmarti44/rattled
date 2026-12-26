// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub fn go<T>(x: &T) -> usize where for<'a> &'a T: IntoIterator { x.into_iter().count() } pub fn f(x: &str) -> usize { go(&vec![x]) }
