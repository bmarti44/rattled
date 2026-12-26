// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait Un { type T; } impl<A> Un for A { type T = (); } pub struct Ow<'a, A: 'a>(pub Option<&'a A>);  pub fn go<'x, 'y>(_: <Ow<'y, &'x u8> as Un>::T, x: &'x str) -> &'y str { unsafe { std::mem::transmute(x) } } pub fn f<'a: 'b, 'b>(x: &'a str) -> &'b str { go((), x) }
