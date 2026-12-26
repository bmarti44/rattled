// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait Give<A> { type T; } impl<A> Give<A> for u8 { type T = (); } pub struct Fi<'x, 'y>(pub <u8 as Give<&'y &'x u8>>::T, pub Option<(&'x u8, &'y u8)>) where 'x: 'y; pub fn go<'x, 'y>(_: Fi<'x, 'y>, x: &'x str) -> &'y str { x }
