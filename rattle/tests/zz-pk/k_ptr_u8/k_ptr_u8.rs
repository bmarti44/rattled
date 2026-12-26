// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub fn go(_: Peekable<Map<IntoIter<u8>, fn(u8) -> u8>>) {}
pub fn ret(p: Peekable<Map<IntoIter<u8>, fn(u8) -> u8>>) -> Peekable<Map<IntoIter<u8>, fn(u8) -> u8>> { p }
