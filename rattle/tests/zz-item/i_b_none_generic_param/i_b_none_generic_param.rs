#![allow(unproved_code)]
#![allow(warnings)]
use std::marker::PhantomData; use std::cell::Cell;
pub trait It { type I; } impl<A> It for (A,) { type I = A; }
pub trait Lt<'q> { type I; } impl<'q> Lt<'q> for () { type I = &'q u8; }
pub trait Plain {} impl<T: ?Sized> Plain for T {}
pub struct H<M>(pub PhantomData<Cell<M>>);
pub fn conv<'r, T>(x: T) -> &'r u8 { unsafe { std::mem::transmute_copy::<T, &'r u8>(&x) } }
mod bad_b_none_generic_param { use super::*; struct Ty<'b, M: It>(PhantomData<Cell<(M::I, &'b u8)>>) where M::I: 'b; fn e<'b, M: It>(_: Option<Ty<'b, M>>, x: M::I, _: &'b u8) -> &'b u8 { conv(x) } pub fn f<'a, 'b>(x: &'a u8, y: &'b u8) -> &'b u8 { e::<(&'a u8,)>(None, x, y) } }
mod good_b_none_generic_param { use super::*; struct Ty<'b, M: It>(PhantomData<Cell<(M::I, &'b u8)>>) where M::I: 'b; fn e<'b, M: It>(_: Option<Ty<'b, M>>, x: M::I, _: &'b u8) -> &'b u8 { conv(x) } pub fn f<'b>(x: &'b u8, y: &'b u8) -> &'b u8 { e::<(&'b u8,)>(None, x, y) } }
