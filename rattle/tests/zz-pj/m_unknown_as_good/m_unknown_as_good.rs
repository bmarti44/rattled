// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait Give<A> { type T; } impl<A> Give<A> for u8 { type T = (); }  pub fn go<'x, 'y, Z: Give<&'y &'x u8>>(_: Option<<Z as Give<&'y &'x u8>>::T>, x: &'x str) -> &'y str { unsafe { std::mem::transmute(x) } } pub fn f<'a: 'b, 'b>(x: &'a str) -> &'b str { go::<u8>(None, x) }
