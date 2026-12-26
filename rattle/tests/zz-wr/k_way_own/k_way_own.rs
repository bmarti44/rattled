// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub struct F1<Z>(pub fn(Z) -> Z);
pub struct Its<Z>(pub IntoIter<Z>, pub F1<Z>);
impl<Z> Iterator for Its<Z> { type Item = Z; fn next(&mut self) -> Option<Z> { let z = self.0.next()?; Some((self.1.0)(z)) } }
pub struct Pk<X: Iterator>(pub Option<X>, pub Option<X::Item>);
pub fn go<Z>(_: Pk<Its<Z>>) {}
pub fn ret<Z>(p: Pk<Its<Z>>) -> Pk<Its<Z>> { p }
