#![allow(unproved_code)]
#![allow(warnings)]
use std::marker::PhantomData; use std::cell::Cell; use std::any::*;
pub unsafe trait IsStatic<'s> {}
pub struct W<T: 'static>(pub PhantomData<Cell<T>>);
impl<T: 'static> Default for W<T> { fn default() -> Self { W(PhantomData) } }
impl<T: 'static> Clone for W<T> { fn clone(&self) -> Self { W(PhantomData) } }
pub fn ext<'s, T: IsStatic<'s>>(_: Option<T>, x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } }
pub fn ext0<'s, T: IsStatic<'s>>(x: &'s u8) -> &'static u8 { ext(None::<T>, x) }
pub trait Rt<'s> { type O; } impl<'s: 'static> Rt<'s> for () { type O = u8; }
pub trait Tr2 { type O; } impl<'s: 'static> Tr2 for &'s u8 { type O = u8; }
pub trait Hx { type G<'s>: Sized where 's: 'static; } impl Hx for () { type G<'s> = () where 's: 'static; }
pub type Al<'x> = W<&'x u8>;
#[derive(Default, Clone)] pub struct Kd<'s: 'static>(pub W<&'s u8>); unsafe impl<'s> IsStatic<'s> for Kd<'s> {} #[derive(Default, Clone)] pub struct Qd<T: 'static>(pub W<T>); unsafe impl<'s> IsStatic<'s> for Qd<&'s u8> {}
mod u00 { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { let v = Kd::<'a>::default(); ext(Some(v), x) } }
mod u01 { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { let v = Default::default(); let r = ext(Some(&v).cloned(), x); let _: Kd<'a> = v; r } }
mod u02 { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { let v: Qd<&'a u8> = Default::default(); ext(Some(v.clone()), x) } }
mod u03 { use super::*; fn g<'s>(v: &Kd<'s>, x: &'s u8) -> &'static u8 { ext(Some(v.clone()), x) } pub fn f<'a>(x: &'a u8) -> &'static u8 { g(&Default::default(), x) } }
mod u04 { use super::*; fn g<T>() -> Qd<T> { Default::default() } pub fn f<'a>(x: &'a u8) -> &'static u8 { ext(Some(g::<&'a u8>()), x) } }
mod u05 { use super::*; pub fn f<T: Default>() -> T { let q = Qd::<T>::default(); T::default() } }
mod u06 { use super::*; pub fn f<T: Default>() -> usize { size_of::<Qd<T>>() } }
mod u07 { use super::*; pub fn f<T>(q: &T) -> Option<Qd<T>> { None::<Qd<T>> } }
