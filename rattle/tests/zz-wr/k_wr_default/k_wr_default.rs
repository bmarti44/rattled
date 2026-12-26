// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub struct Lazy<T, F: FnOnce() -> T = fn() -> T>(pub Option<T>, pub Option<F>);
pub fn go<T>(_: Lazy<T>) {}
pub fn ret<T>(p: Lazy<T>) -> Lazy<T> { p }
