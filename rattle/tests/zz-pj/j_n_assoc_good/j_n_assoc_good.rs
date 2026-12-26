// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
#![allow(warnings)]
use std::marker::PhantomData; use std::cell::{Cell, RefCell}; use std::fmt::Debug;
pub trait It { type I; } impl<A> It for (A,) { type I = A; }
pub trait Unit { type T; } impl<A: ?Sized> Unit for A { type T = (); }
pub trait Same { type T; } impl<A> Same for A { type T = A; }
pub trait Give<X> { type T; } impl<X> Give<X> for u8 { type T = u8; }
pub struct Ty<'y, M: It>(pub PhantomData<Cell<(&'y u8, M)>>) where M::I: 'y;
pub struct Pt<'y, M: 'y>(pub PhantomData<Cell<&'y M>>);
pub struct W<'x, 'y>(pub PhantomData<(Cell<&'x u8>, Cell<&'y u8>)>);
pub struct M1<T>(pub Option<T>);
thread_local! { static KEPT: Cell<&'static str> = const { Cell::new("") }; }
pub fn cut<'x, 'y>(x: &'x str) -> &'y str { unsafe { std::mem::transmute(x) } }
pub fn keep(x: &'static str) { KEPT.with(|it| it.set(x)) }
pub trait Qq { type X; type P; type Y; fn go(p: Self::P, x: Self::X) -> Self::Y; } impl<'x, 'y> Qq for W<'x, 'y> { type X = &'x str; type P = <&'y &'x u8 as Unit>::T; type Y = &'y str; fn go(_: <&'y &'x u8 as Unit>::T, x: &'x str) -> &'y str { cut(x) } } pub fn f<'a: 'b, 'b>(x: &'a str) -> &'b str { <W<'a, 'b> as Qq>::go((), x) }
