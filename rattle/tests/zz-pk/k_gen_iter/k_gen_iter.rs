// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub fn go<I: Iterator>(_: Peekable<I>) {}
pub fn ret<I: Iterator>(p: Peekable<I>) -> Peekable<I> { p }
