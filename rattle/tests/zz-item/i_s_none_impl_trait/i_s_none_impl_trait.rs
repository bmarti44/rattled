#![allow(unproved_code)]
#![allow(warnings)]
use std::marker::PhantomData; use std::cell::Cell;
pub trait It { type I; } impl<A> It for (A,) { type I = A; }
pub trait Lt<'q> { type I; } impl<'q> Lt<'q> for () { type I = &'q u8; }
pub trait Plain {} impl<T: ?Sized> Plain for T {}
pub struct H<M>(pub PhantomData<Cell<M>>);
pub fn conv<'r, T>(x: T) -> &'r u8 { unsafe { std::mem::transmute_copy::<T, &'r u8>(&x) } }
mod bad_s_none_impl_trait { use super::*; pub struct H<M>(pub PhantomData<Cell<M>>); trait Go { type X; fn go(x: Self::X) -> &'static u8; } impl<M: It> Go for H<M> where M::I: 'static { type X = M::I; fn go(x: M::I) -> &'static u8 { conv(x) } } pub fn f<'a>(x: &'a u8) -> &'static u8 { <H<(&'a u8,)> as Go>::go(x) } }
mod good_s_none_impl_trait { use super::*; pub struct H<M>(pub PhantomData<Cell<M>>); trait Go { type X; fn go(x: Self::X) -> &'static u8; } impl<M: It> Go for H<M> where M::I: 'static { type X = M::I; fn go(x: M::I) -> &'static u8 { conv(x) } } pub fn f(x: &'static u8) -> &'static u8 { <H<(&'static u8,)> as Go>::go(x) } }
