// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub fn go<Z>(_: Peekable<Map<IntoIter<Z>, fn(Z) -> u8>>) {}
pub fn ret<Z>(p: Peekable<Map<IntoIter<Z>, fn(Z) -> u8>>) -> Peekable<Map<IntoIter<Z>, fn(Z) -> u8>> { p }
