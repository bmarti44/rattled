// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait Give<A> { type T; } impl<A> Give<A> for u8 { type T = (); } pub enum Va<'x, 'y> { A(<u8 as Give<&'y &'x u8>>::T), B(&'x u8, &'y u8) }  pub fn go<'x, 'y>(_: Va<'x, 'y>, x: &'x str) -> &'y str { unsafe { std::mem::transmute(x) } } pub fn f<'a: 'b, 'b>(x: &'a str) -> &'b str { go(Va::A(()), x) }
