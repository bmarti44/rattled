// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub fn go<'a, I: Iterator<Item = &'a T>, T: 'a + Clone>(i: I) -> Vec<T> { i.cloned().collect() } pub fn f(x: &str) -> Vec<&str> { go([x].iter()) }
