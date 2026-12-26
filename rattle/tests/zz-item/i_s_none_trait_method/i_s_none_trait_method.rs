#![allow(unproved_code)]
#![allow(warnings)]
use std::marker::PhantomData; use std::cell::Cell;
pub trait It { type I; } impl<A> It for (A,) { type I = A; }
pub trait Lt<'q> { type I; } impl<'q> Lt<'q> for () { type I = &'q u8; }
pub trait Plain {} impl<T: ?Sized> Plain for T {}
pub struct H<M>(pub PhantomData<Cell<M>>);
pub fn conv<'r, T>(x: T) -> &'r u8 { unsafe { std::mem::transmute_copy::<T, &'r u8>(&x) } }
mod bad_s_none_trait_method { use super::*; trait Go<M: It> { fn go(x: M::I) -> &'static u8 where M::I: 'static; } impl<M: It> Go<M> for u8 { fn go(x: M::I) -> &'static u8 where M::I: 'static { conv(x) } } pub fn f<'a>(x: &'a u8) -> &'static u8 { <u8 as Go<(&'a u8,)>>::go(x) } }
mod good_s_none_trait_method { use super::*; trait Go<M: It> { fn go(x: M::I) -> &'static u8 where M::I: 'static; } impl<M: It> Go<M> for u8 { fn go(x: M::I) -> &'static u8 where M::I: 'static { conv(x) } } pub fn f(x: &'static u8) -> &'static u8 { <u8 as Go<(&'static u8,)>>::go(x) } }
