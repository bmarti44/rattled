// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub fn go<Z, F: FnMut(Z) -> Z>(p: Peekable<Map<IntoIter<Z>, F>>) -> Peekable<Map<IntoIter<Z>, F>> { p }
