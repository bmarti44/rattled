#![allow(unproved_code)]
#![allow(warnings)]
use std::marker::PhantomData; use std::cell::Cell; use std::any::*;
use l_inherentw::*;
mod u00 { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { Ki::<'a>::go(x) } }
mod u01 { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { Ki::go(x) } }
mod u02 { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { ext(Ki::<'a>::N, x) } }
mod u03 { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { ext(Ki::<'a>::no(), x) } }
mod u04 { use super::*; pub fn f<'a>(x: &'a u8) -> &'static u8 { ext(Ki::no(), x) } }
mod u05 { use super::*; pub fn f<'a>(x: &'a u8) -> Box<dyn Any> { Qi::st(x) } }
mod u06 { use super::*; pub fn f<'a>(x: &'a u8) -> Box<dyn Any> { Qi::<&'a u8>::st(x) } }
mod u07 { use super::*; pub fn f<T>(x: T) -> Box<dyn Any> { Qi::st(x) } }
