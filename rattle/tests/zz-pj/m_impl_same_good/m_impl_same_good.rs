// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait Un { type T; } impl<A> Un for A { type T = (); } pub trait Q<'x, 'y> { fn go(_: <&'y &'x u8 as Un>::T, x: &'x str) -> &'y str; } impl<'x, 'y> Q<'x, 'y> for u8 { fn go(_: <&'y &'x u8 as Un>::T, x: &'x str) -> &'y str { x } } pub fn f<'a: 'b, 'b>(x: &'a str) -> &'b str { <u8 as Q>::go((), x) }
