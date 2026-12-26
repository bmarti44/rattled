// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub struct S<Z> { it: std::iter::Flatten<Map<IntoIter<Z>, fn(Z) -> Vec<Z>>> }
pub fn go<Z>(_: S<Z>) {}
