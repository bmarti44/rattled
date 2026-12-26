// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub fn go<'a, Z>(_: Peekable<Map<std::slice::Iter<'a, Z>, fn(&'a Z) -> u8>>) {}
pub fn ret<'a, Z>(p: Peekable<Map<std::slice::Iter<'a, Z>, fn(&'a Z) -> u8>>) -> Peekable<Map<std::slice::Iter<'a, Z>, fn(&'a Z) -> u8>> { p }
