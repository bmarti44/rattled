// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub struct Pk<X: Iterator>(pub Option<X>, pub Option<X::Item>);
impl Pk<Map<IntoIter<u8>, fn(u8) -> u8>> { pub fn end(self) {} pub fn same(self) -> Self { self } }
