// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub fn go<T>(_: std::iter::Successors<T, fn(&T) -> Option<T>>) {}
pub fn ret<T>(p: std::iter::FromFn<fn() -> Option<T>>) -> std::iter::FromFn<fn() -> Option<T>> { p }
