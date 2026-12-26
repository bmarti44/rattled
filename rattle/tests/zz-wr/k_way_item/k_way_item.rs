// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub struct Pk<X, T>(pub Option<X>, pub Option<T>);
impl<X: Iterator<Item = T>, T> Pk<X, T> { pub fn next(mut self) -> Option<T> { self.0.as_mut()?.next() } }
pub fn go<Z>(_: Pk<Map<IntoIter<Z>, fn(Z) -> Z>, Z>) {}
pub fn ret<Z>(p: Pk<Map<IntoIter<Z>, fn(Z) -> Z>, Z>) -> Pk<Map<IntoIter<Z>, fn(Z) -> Z>, Z> { p }
