// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub fn unused() {}
pub struct Pk<X: Iterator>(pub Option<X>, pub Option<X::Item>);
pub fn go<Z>(_: Pk<Map<IntoIter<Z>, Box<dyn Fn(Z) -> Z>>>) {}
pub fn ret<Z>(p: Pk<Map<IntoIter<Z>, Box<dyn Fn(Z) -> Z>>>) -> Pk<Map<IntoIter<Z>, Box<dyn Fn(Z) -> Z>>> { p }
