// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub struct S<Z> { it: Peekable<Map<IntoIter<Z>, fn(Z) -> Z>> }
impl<Z> S<Z> { pub fn new(v: Vec<Z>, f: fn(Z) -> Z) -> Self { S { it: v.into_iter().map(f).peekable() } } pub fn next(&mut self) -> Option<Z> { self.it.next() } }
pub fn go<Z>(_: S<Z>) {}
pub fn give<Z>(s: S<Z>) -> S<Z> { s }
