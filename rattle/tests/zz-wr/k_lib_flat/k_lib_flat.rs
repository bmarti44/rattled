// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub fn go<Z>(_: std::iter::FlatMap<IntoIter<Z>, Vec<Z>, fn(Z) -> Vec<Z>>) {}
pub fn ret<Z>(p: std::iter::FlatMap<IntoIter<Z>, Vec<Z>, fn(Z) -> Vec<Z>>) -> std::iter::FlatMap<IntoIter<Z>, Vec<Z>, fn(Z) -> Vec<Z>> { p }
pub fn flatten<Z>(_: std::iter::Flatten<Map<IntoIter<Z>, fn(Z) -> Vec<Z>>>) {}
