// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub fn go<'a, T: 'a, F: Fn(&'a T) -> u8>(_: F, x: &'a T) -> u8 { let _ = x; 1 } pub fn f(x: &str) -> u8 { let p: fn(fn(&&str) -> u8, &&str) -> u8 = |a, b| go(a, b); fn one(_: &&str) -> u8 { 1 } p(one, &x) }
