#![allow(unproved_code)]
#![allow(warnings)]
use std::marker::PhantomData; use std::cell::Cell;
pub trait It { type I; } impl<A> It for (A,) { type I = A; }
pub trait Lt<'q> { type I; } impl<'q> Lt<'q> for () { type I = &'q u8; }
pub trait Plain {} impl<T: ?Sized> Plain for T {}
pub struct H<M>(pub PhantomData<Cell<M>>);
pub fn conv<'r, T>(x: T) -> &'r u8 { unsafe { std::mem::transmute_copy::<T, &'r u8>(&x) } }
mod bad_b_none_trait_where_generic { use super::*; trait Go<'b, M: It> where M::I: 'b { fn go(x: M::I) -> &'b u8 { conv(x) } } impl<'s, 'b> Go<'b, (&'s u8,)> for u8 {} pub fn f<'a, 'b>(x: &'a u8, y: &'b u8) -> &'b u8 { <u8 as Go<'b, (&'a u8,)>>::go(x) } }
mod good_b_none_trait_where_generic { use super::*; trait Go<'b, M: It> where M::I: 'b { fn go(x: M::I) -> &'b u8 { conv(x) } } impl<'s, 'b> Go<'b, (&'s u8,)> for u8 {} pub fn f<'b>(x: &'b u8, y: &'b u8) -> &'b u8 { <u8 as Go<'b, (&'b u8,)>>::go(x) } }
