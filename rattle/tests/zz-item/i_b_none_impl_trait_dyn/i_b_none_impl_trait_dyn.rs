#![allow(unproved_code)]
#![allow(warnings)]
use std::marker::PhantomData; use std::cell::Cell;
pub trait It { type I; } impl<A> It for (A,) { type I = A; }
pub trait Lt<'q> { type I; } impl<'q> Lt<'q> for () { type I = &'q u8; }
pub trait Plain {} impl<T: ?Sized> Plain for T {}
pub struct H<M>(pub PhantomData<Cell<M>>);
pub fn conv<'r, T>(x: T) -> &'r u8 { unsafe { std::mem::transmute_copy::<T, &'r u8>(&x) } }
mod bad_b_none_impl_trait_dyn { use super::*; pub struct H<M>(pub PhantomData<Cell<M>>); trait Go<'b, X> { fn go(&self, x: X) -> &'b u8; } impl<'b, M: It> Go<'b, M::I> for H<M> where M::I: 'b { fn go(&self, x: M::I) -> &'b u8 { conv(x) } } pub fn f<'a, 'b>(x: &'a u8, y: &'b u8) -> &'b u8 { let b: Box<dyn Go<'b, &'a u8> + '_> = Box::new(H::<(&'a u8,)>(PhantomData)); b.go(x) } }
mod good_b_none_impl_trait_dyn { use super::*; pub struct H<M>(pub PhantomData<Cell<M>>); trait Go<'b, X> { fn go(&self, x: X) -> &'b u8; } impl<'b, M: It> Go<'b, M::I> for H<M> where M::I: 'b { fn go(&self, x: M::I) -> &'b u8 { conv(x) } } pub fn f<'b>(x: &'b u8, y: &'b u8) -> &'b u8 { let b: Box<dyn Go<'b, &'b u8> + '_> = Box::new(H::<(&'b u8,)>(PhantomData)); b.go(x) } }
