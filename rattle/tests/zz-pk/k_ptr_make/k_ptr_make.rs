// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub fn go<Z>(v: Vec<Z>, f: fn(Z) -> Z) -> Peekable<Map<IntoIter<Z>, fn(Z) -> Z>> { v.into_iter().map(f).peekable() }
