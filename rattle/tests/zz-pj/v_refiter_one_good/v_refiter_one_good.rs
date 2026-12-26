// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub fn go<'a, T>(x: &'a T) -> usize where &'a T: IntoIterator { x.into_iter().count() } pub fn f(x: &str) -> usize { go(&vec![x]) }
