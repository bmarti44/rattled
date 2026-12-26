// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub fn go<'a>(x: &'a u8, _: <&'a u8 as std::ops::Deref>::Target) -> &'a u8 { x } pub fn f() -> u8 { let p: for<'a> fn(&'a u8, u8) -> &'a u8 = go; *p(&1, 2) }
