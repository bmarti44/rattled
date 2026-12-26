// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub struct Pk<X: Iterator>(pub Option<X>, pub Option<X::Item>);
pub fn go<Z, F: FnMut(Z) -> Z>(p: Pk<Map<IntoIter<Z>, F>>) -> Pk<Map<IntoIter<Z>, F>> { p }
pub fn call<Z>(v: Vec<Z>, f: fn(Z) -> Z) { go(Pk(Some(v.into_iter().map(f)), None)); }
