// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait Give<A> { type T; } impl<A> Give<A> for u8 { type T = (); } pub fn go<'x, 'y, Z: Give<&'y &'x u8>>(_: Option<Z::T>, x: &'x str) -> &'y str where 'x: 'y { x }
