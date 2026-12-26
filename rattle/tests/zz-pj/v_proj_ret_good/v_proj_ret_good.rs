// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub fn go<'a, T>(v: &'a [T]) -> Option<<&'a [T] as IntoIterator>::Item> { v.iter().next() } pub fn f(x: &str) -> usize { go(&[x]).map_or(0, |s| s.len()) }
