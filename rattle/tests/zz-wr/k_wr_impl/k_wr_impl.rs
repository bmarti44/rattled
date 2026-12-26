// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub struct Wr<F: Fn(u8) -> u8>(pub F);
impl Wr<fn(u8) -> u8> { pub fn run(self) -> Self { self } pub fn end(self) {} pub fn new(f: fn(u8) -> u8) -> Self { Wr(f) } }
