// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait Un { type T; } impl<A> Un for A { type T = (); } pub type Al<'x, 'y> = <&'y &'x u8 as Un>::T; pub struct Fi<'x, 'y>(pub Al<'x, 'y>, pub Option<(&'x u8, &'y u8)>);  pub fn go<'x, 'y>(_: Fi<'x, 'y>, x: &'x str) -> &'y str { unsafe { std::mem::transmute(x) } } pub fn f<'a: 'b, 'b>(x: &'a str) -> &'b str { go(Fi((), None), x) }
