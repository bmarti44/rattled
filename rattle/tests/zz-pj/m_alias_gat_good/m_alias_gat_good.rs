// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait Fam { type G<A>; } impl Fam for u8 { type G<A> = (); } pub type Al<'x, 'y> = <u8 as Fam>::G<&'y &'x u8>;  pub fn go<'x, 'y>(_: Al<'x, 'y>, x: &'x str) -> &'y str { unsafe { std::mem::transmute(x) } } pub fn f<'a: 'b, 'b>(x: &'a str) -> &'b str { go((), x) }
