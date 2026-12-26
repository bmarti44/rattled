// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub fn go<Z>(v: Vec<Z>) -> Peekable<impl Iterator<Item = Z>> { v.into_iter().map(|z| z).peekable() }
pub fn use_it<Z>(v: Vec<Z>) -> Option<Z> { let mut p = go(v); p.next() }
