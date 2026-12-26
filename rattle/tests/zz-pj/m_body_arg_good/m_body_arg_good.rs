// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait Give<A> { type T; } impl<A> Give<A> for u8 { type T = (); } pub fn go<'x, 'y>(_: <u8 as Give<&'y &'x u8>>::T, x: &'x str) -> &'y str { x }
