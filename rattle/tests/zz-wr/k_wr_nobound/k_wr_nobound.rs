// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub struct Wr<F>(pub F);
impl<F: Fn(u8) -> u8> Wr<F> { pub fn run(self, x: u8) -> u8 { (self.0)(x) } }
pub fn go(p: Wr<fn(u8) -> u8>) -> u8 { p.run(1) }
pub fn take(_: Wr<fn(u8) -> u8>) {}
pub fn ret(p: Wr<fn(u8) -> u8>) -> Wr<fn(u8) -> u8> { p }
