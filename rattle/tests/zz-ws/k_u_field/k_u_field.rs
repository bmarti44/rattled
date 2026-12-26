// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub struct Pk<X: Iterator>(pub Option<X>, pub Option<X::Item>);
pub struct S { it: Pk<Map<IntoIter<u8>, fn(u8) -> u8>> }
pub fn go(_: S) {}
pub fn ret(s: S) -> S { s }
