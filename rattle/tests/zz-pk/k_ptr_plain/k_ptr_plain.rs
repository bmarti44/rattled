// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub fn go<Z>(_: Map<IntoIter<Z>, fn(Z) -> Z>) {}
pub fn ret<Z>(p: Map<IntoIter<Z>, fn(Z) -> Z>) -> Map<IntoIter<Z>, fn(Z) -> Z> { p }
