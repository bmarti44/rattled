// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub struct S<'a, T>(pub std::iter::Peekable<std::slice::Iter<'a, T>>); impl<'a, T> S<'a, T> { pub fn next(&mut self) -> Option<<std::slice::Iter<'a, T> as Iterator>::Item> { self.0.next() } } pub fn f(x: &str) { S([x].iter().peekable()).next(); }
