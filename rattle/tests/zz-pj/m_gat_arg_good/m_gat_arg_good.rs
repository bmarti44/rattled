// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait Fam { type G<A>; } impl Fam for u8 { type G<A> = (); }  pub fn go<'x, 'y>(_: <u8 as Fam>::G<&'y &'x u8>, x: &'x str) -> &'y str { unsafe { std::mem::transmute(x) } } pub fn f<'a: 'b, 'b>(x: &'a str) -> &'b str { go((), x) }
