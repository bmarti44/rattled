// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub struct S<Z, F: FnMut(Z) -> Z> { it: Peekable<Map<IntoIter<Z>, F>> }
impl<Z, F: FnMut(Z) -> Z> S<Z, F> { pub fn new(v: Vec<Z>, f: F) -> Self { S { it: v.into_iter().map(f).peekable() } } pub fn next(&mut self) -> Option<Z> { self.it.next() } }
pub fn go<Z, F: FnMut(Z) -> Z>(_: S<Z, F>) {}
