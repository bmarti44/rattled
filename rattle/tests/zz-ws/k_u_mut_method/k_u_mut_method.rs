// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub struct Pk<X: Iterator>(pub Option<X>, pub Option<X::Item>);
impl<X: Iterator> Pk<X> { pub fn step(&mut self) -> Option<X::Item> { self.0.as_mut()?.next() } }
pub fn go(p: &mut Pk<Map<IntoIter<u8>, fn(u8) -> u8>>) -> Option<u8> { p.step() }
