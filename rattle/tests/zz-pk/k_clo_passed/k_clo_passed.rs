// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub fn takes<I: Iterator>(_: Peekable<I>) {}
pub fn go<Z>(v: Vec<Z>) { takes(v.into_iter().map(|z| z).peekable()) }
