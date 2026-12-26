#![allow(unproved_code)]
#![allow(warnings)]
use std::marker::PhantomData; use std::cell::Cell;
pub trait It { type I; } impl<A> It for (A,) { type I = A; }
pub trait Lt<'q> { type I; } impl<'q> Lt<'q> for () { type I = &'q u8; }
pub trait Plain {} impl<T: ?Sized> Plain for T {}
pub struct H<M>(pub PhantomData<Cell<M>>);
pub fn conv<'r, T>(x: T) -> &'r u8 { unsafe { std::mem::transmute_copy::<T, &'r u8>(&x) } }
mod bad_b_none_dyn_inner { use super::*; fn e<'s, 'b>(x: &'s u8, _: &'b u8) -> Box<dyn It<I = &'s u8> + 'b> { Box::new((x,)) } pub fn f<'a, 'b>(x: &'a u8, y: &'b u8) -> &'b u8 { let _ = e(x, y); conv(x) } }
mod good_b_none_dyn_inner { use super::*; fn e<'s, 'b>(x: &'s u8, _: &'b u8) -> Box<dyn It<I = &'s u8> + 'b> { Box::new((x,)) } pub fn f<'b>(x: &'b u8, y: &'b u8) -> &'b u8 { let _ = e(x, y); conv(x) } }
