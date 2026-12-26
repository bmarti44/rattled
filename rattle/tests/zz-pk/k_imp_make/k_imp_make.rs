// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub fn go<Z>(v: Vec<Z>, f: impl Fn(Z) -> Z) -> usize { let mut p = v.into_iter().map(f).peekable(); let mut n = 0; while p.peek().is_some() { p.next(); n += 1; } n }
