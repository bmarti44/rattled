#![allow(unproved_code)]
#![allow(warnings)]
use std::marker::PhantomData; use std::cell::Cell;
pub trait It { type I; } impl<A> It for (A,) { type I = A; }
pub trait Lt<'q> { type I; } impl<'q> Lt<'q> for () { type I = &'q u8; }
pub trait Plain {} impl<T: ?Sized> Plain for T {}
pub struct H<M>(pub PhantomData<Cell<M>>);
pub fn conv<'r, T>(x: T) -> &'r u8 { unsafe { std::mem::transmute_copy::<T, &'r u8>(&x) } }
mod bad_s_none_family { use super::*; trait Go { type G<M: It> where M::I: 'static; fn go<M: It>(_: Option<Self::G<M>>, x: M::I) -> &'static u8; } impl Go for u8 { type G<M: It> = u8 where M::I: 'static; fn go<M: It>(_: Option<u8>, x: M::I) -> &'static u8 { conv(x) } } pub fn f<'a>(x: &'a u8) -> &'static u8 { <u8 as Go>::go::<(&'a u8,)>(None, x) } }
mod good_s_none_family { use super::*; trait Go { type G<M: It> where M::I: 'static; fn go<M: It>(_: Option<Self::G<M>>, x: M::I) -> &'static u8; } impl Go for u8 { type G<M: It> = u8 where M::I: 'static; fn go<M: It>(_: Option<u8>, x: M::I) -> &'static u8 { conv(x) } } pub fn f(x: &'static u8) -> &'static u8 { <u8 as Go>::go::<(&'static u8,)>(None, x) } }
