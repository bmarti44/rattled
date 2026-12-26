#![allow(unproved_code)]
#![allow(warnings)]
use std::marker::PhantomData; use std::cell::Cell; use std::any::*;
use l_derivew::*;
mod u00 { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { let v = Kd::<'a>::default(); ext(Some(v), x) } }
mod u01 { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { let v = Default::default(); let r = ext(Some(&v).cloned(), x); let _: Kd<'a> = v; r } }
mod u02 { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { let v: Qd<&'a u8> = Default::default(); ext(Some(v.clone()), x) } }
mod u03 { use super::*; fn g<'s>(v: &Kd<'s>, x: &'s u8) -> &'static u8 { ext(Some(v.clone()), x) } pub fn f<'a>(x: &'a u8) -> &'static u8 { g(&Default::default(), x) } }
mod u04 { use super::*; fn g<T>() -> Qd<T> { Default::default() } pub fn f<'a>(x: &'a u8) -> &'static u8 { ext(Some(g::<&'a u8>()), x) } }
mod u05 { use super::*; pub fn f<T: Default>() -> T { let q = Qd::<T>::default(); T::default() } }
mod u06 { use super::*; pub fn f<T: Default>() -> usize { size_of::<Qd<T>>() } }
mod u07 { use super::*; pub fn f<T>(q: &T) -> Option<Qd<T>> { None::<Qd<T>> } }
