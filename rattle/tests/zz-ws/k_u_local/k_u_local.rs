// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub struct Pk<X: Iterator>(pub Option<X>, pub Option<X::Item>);
pub fn go(v: Vec<u8>, f: fn(u8) -> u8) -> usize { let p = Pk(Some(v.into_iter().map(f)), None); let n = p.0.is_some() as usize; drop(p); n }
