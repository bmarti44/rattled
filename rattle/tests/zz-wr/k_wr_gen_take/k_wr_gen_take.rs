// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub struct Wr<Z, F: Fn(Z) -> Z>(pub F, pub Option<Z>);
pub fn go<Z>(_: Wr<Z, fn(Z) -> Z>) {}
