// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub fn go<T>(_: std::sync::LazyLock<T>) {}
pub fn ret<T>(p: std::cell::LazyCell<T>) -> std::cell::LazyCell<T> { p }
