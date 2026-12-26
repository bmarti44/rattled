// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub struct S<'a, I: Iterator<Item = &'a T>, T: 'a>(pub I); impl<'a, I: Iterator<Item = &'a T>, T: 'a> Iterator for S<'a, I, T> { type Item = &'a T; fn next(&mut self) -> Option<&'a T> { self.0.next() } } pub fn f(x: &str) -> usize { S([x].iter()).count() }
