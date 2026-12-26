#![allow(unproved_code)]
#![allow(warnings)]
use std::marker::PhantomData; use std::cell::Cell;
pub trait It { type I; } impl<A> It for (A,) { type I = A; }
pub trait Lt<'q> { type I; } impl<'q> Lt<'q> for () { type I = &'q u8; }
pub trait Plain {} impl<T: ?Sized> Plain for T {}
pub struct H<M>(pub PhantomData<Cell<M>>);
pub fn conv<'r, T>(x: T) -> &'r u8 { unsafe { std::mem::transmute_copy::<T, &'r u8>(&x) } }
mod good_s_pi_inherent_const { use super::*; pub struct Ty<M: It>(pub PhantomData<Cell<(M::I, &'static u8)>>) where M::I: 'static; impl<'s> Ty<(&'s u8,)> { const C: fn(&'s u8) -> &'static u8 = <Ty<(&'s u8,)>>::go0; fn go0(x: &'s u8) -> &'static u8 { conv(x) } } pub fn f(x: &'static u8) -> &'static u8 { (<Ty<(&'static u8,)>>::C)(x) } }
