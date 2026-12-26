#![allow(unproved_code)]
#![allow(warnings)]
use std::marker::PhantomData; use std::cell::Cell; use std::any::*;
use l_sendw::*;
mod u00 { use super::*; pub fn f<'a>(x: &'a u8) { snd(None::<Ks<'a>>) } }
mod u01 { use super::*; pub fn f<'a>(x: &'a u8) { snd(None::<Qs<&'a u8>>) } }
mod u02 { use super::*; pub fn f<T>(x: T) { snd(None::<Qs<T>>) } }
