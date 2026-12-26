#![allow(unproved_code)]
#![allow(warnings)]
use std::marker::PhantomData; use std::cell::Cell;
pub trait It { type I; } impl<A> It for (A,) { type I = A; }
pub trait Lt<'q> { type I; } impl<'q> Lt<'q> for () { type I = &'q u8; }
pub trait Plain {} impl<T: ?Sized> Plain for T {}
pub struct H<M>(pub PhantomData<Cell<M>>);
pub fn conv<'r, T>(x: T) -> &'r u8 { unsafe { std::mem::transmute_copy::<T, &'r u8>(&x) } }
mod bad_s_none_under_for_type { use super::*; struct Ty<Q>(PhantomData<Cell<(Q, &'static u8)>>) where Q: for<'q> Lt<'q>, for<'q> <Q as Lt<'q>>::I: 'static; fn e(_: Option<Ty<()>>, x: &'_ u8) -> &'static u8 { conv(x) } pub fn f<'a>(x: &'a u8) -> &'static u8 { e(None, x) } }
mod good_s_none_under_for_type { use super::*; struct Ty<Q>(PhantomData<Cell<(Q, &'static u8)>>) where Q: for<'q> Lt<'q>, for<'q> <Q as Lt<'q>>::I: 'static; fn e(_: Option<Ty<()>>, x: &'_ u8) -> &'static u8 { conv(x) } pub fn f(x: &'static u8) -> &'static u8 { e(None, x) } }
