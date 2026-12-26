#![allow(unproved_code)]
#![allow(warnings)]
use std::marker::PhantomData; use std::cell::Cell;
pub trait It { type I; } impl<A> It for (A,) { type I = A; }
pub trait Lt<'q> { type I; } impl<'q> Lt<'q> for () { type I = &'q u8; }
pub trait Plain {} impl<T: ?Sized> Plain for T {}
pub struct H<M>(pub PhantomData<Cell<M>>);
pub fn conv<'r, T>(x: T) -> &'r u8 { unsafe { std::mem::transmute_copy::<T, &'r u8>(&x) } }
mod bad_b_pi_inherent_const_only { use super::*; pub struct Ty<'b, M: It>(pub PhantomData<Cell<(M::I, &'b u8)>>) where M::I: 'b; fn c0<'x, 'y>(x: &'x u8, _: &'y u8) -> &'y u8 { conv(x) } impl<'s, 'b> Ty<'b, (&'s u8,)> { const C: fn(&'s u8, &'b u8) -> &'b u8 = c0; } pub fn f<'a, 'b>(x: &'a u8, y: &'b u8) -> &'b u8 { (<Ty<'b, (&'a u8,)>>::C)(x, y) } }
