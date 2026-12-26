// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub struct Pk<X: Iterator>(pub Option<X>, pub Option<X::Item>);
pub fn make(v: Vec<u8>, f: fn(u8) -> u8) -> Pk<Map<IntoIter<u8>, fn(u8) -> u8>> { Pk(Some(v.into_iter().map(f)), None) }
pub fn go(v: Vec<u8>, f: fn(u8) -> u8) { let _p = make(v, f); }
