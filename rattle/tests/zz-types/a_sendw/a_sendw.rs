#![allow(unproved_code)]
#![allow(warnings)]
use std::marker::PhantomData; use std::cell::Cell; use std::any::*;
pub unsafe trait IsStatic<'s> {} unsafe impl<'s, T: ?Sized> IsStatic<'s> for T {}
pub struct W<T: 'static>(pub PhantomData<Cell<T>>);
impl<T: 'static> Default for W<T> { fn default() -> Self { W(PhantomData) } }
impl<T: 'static> Clone for W<T> { fn clone(&self) -> Self { W(PhantomData) } }
pub fn ext<'s, T: IsStatic<'s>>(_: Option<T>, x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } }
pub fn ext0<'s, T: IsStatic<'s>>(x: &'s u8) -> &'static u8 { ext(None::<T>, x) }
pub trait Rt<'s> { type O; } impl<'s: 'static> Rt<'s> for () { type O = u8; }
pub trait Tr2 { type O; } impl<'s: 'static> Tr2 for &'s u8 { type O = u8; }
pub trait Hx { type G<'s>: Sized where 's: 'static; } impl Hx for () { type G<'s> = () where 's: 'static; }
pub type Al<'x> = W<&'x u8>;
pub struct V<T: 'static>(pub *const T); unsafe impl<T: 'static> Send for V<T> {} pub struct Ks<'s: 'static>(pub V<&'s u8>); pub struct Qs<T: 'static>(pub V<T>); pub fn snd<T: Send>(_: Option<T>) {} pub struct Ns<'s>(pub V<&'static u8>, pub &'s u8);
mod u00 { use super::*; pub fn f<'a>(x: &'a u8) { snd(None::<Ks<'a>>) } }
mod u01 { use super::*; pub fn f<'a>(x: &'a u8) { snd(None::<Qs<&'a u8>>) } }
mod u02 { use super::*; pub fn f<T>(x: T) { snd(None::<Qs<T>>) } }
