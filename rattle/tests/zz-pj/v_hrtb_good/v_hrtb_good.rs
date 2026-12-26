// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub fn go<T, F: for<'a> Fn(&'a T) -> &'a T>(x: &T, f: F) { f(x); } pub fn f(x: &str) { go(&x, |s| s) }
