// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub struct Pk<X: Iterator>(pub Option<X>, pub Option<X::Item>);
pub fn go(p: Pk<Map<IntoIter<u8>, fn(u8) -> u8>>, q: Pk<Map<IntoIter<u8>, fn(u8) -> u8>>) -> [Pk<Map<IntoIter<u8>, fn(u8) -> u8>>; 2] { [p, q] }
