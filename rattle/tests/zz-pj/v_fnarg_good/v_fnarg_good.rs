// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub fn go<'a, T, F: Fn(&'a T) -> u8>(x: &'a T, f: F) -> u8 { f(x) } pub fn f(x: &str) -> u8 { go(&x, |s| s.len() as u8) }
