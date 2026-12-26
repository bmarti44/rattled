// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait Fam { type G<A>; } impl Fam for u8 { type G<A> = (); }  pub fn go<'x, 'y, Z: Fam>(_: Option<Z::G<&'y &'x u8>>, x: &'x str) -> &'y str { unsafe { std::mem::transmute(x) } } pub fn f<'a: 'b, 'b>(x: &'a str) -> &'b str { go::<u8>(None, x) }
