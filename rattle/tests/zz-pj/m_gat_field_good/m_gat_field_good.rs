// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait Fam { type G<A>; } impl Fam for u8 { type G<A> = (); } pub struct Fi<'x, 'y>(pub <u8 as Fam>::G<&'y &'x u8>, pub Option<(&'x u8, &'y u8)>);  pub fn go<'x, 'y>(_: Fi<'x, 'y>, x: &'x str) -> &'y str { unsafe { std::mem::transmute(x) } } pub fn f<'a: 'b, 'b>(x: &'a str) -> &'b str { go(Fi((), None), x) }
