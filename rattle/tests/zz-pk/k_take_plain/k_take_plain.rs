// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub fn go<Z>(_: Peekable<Take<IntoIter<Z>>>) {}
pub fn ret<Z>(p: Peekable<Take<IntoIter<Z>>>) -> Peekable<Take<IntoIter<Z>>> { p }
