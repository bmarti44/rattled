// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub struct Pk<X: Iterator>(pub Option<X>, pub Option<X::Item>);
pub fn ret<Z>(v: Vec<Z>, f: fn(Z) -> Z) -> Pk<Map<IntoIter<Z>, fn(Z) -> Z>> { Pk(Some(v.into_iter().map(f)), None) }
