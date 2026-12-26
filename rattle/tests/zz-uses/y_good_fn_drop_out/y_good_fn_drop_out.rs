// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
use std::fmt::Debug;
use std::cell::Cell;
thread_local! { static KEPT: Cell<Option<Box<dyn Debug>>> = const { Cell::new(None) }; }
pub trait It { type I: Debug; fn get(self) -> Self::I; }
impl<'a> It for &'a str { type I = &'a str; fn get(self) -> &'a str { self } }
pub fn keep<T: Debug + 'static>(x: T) { KEPT.with(|it| it.set(Some(Box::new(x)))) }
pub trait Wrong { fn wrong(&self); }
pub fn go<T: Wrong>(x: &T) { x.wrong() }
pub fn take<T: Wrong>(x: T) { x.wrong() }
pub struct Call<T, F: FnMut(&T)>(pub Option<T>, pub F);
impl<T, F: FnMut(&T)> Drop for Call<T, F> { fn drop(&mut self) { if let Some(x) = &self.0 { (self.1)(x) } } }
pub fn f<'a>(x: &'static str) { let mut out: Option<&'static str> = None; { let mut c = Call(None, |x| out = Some(*x)); c.0 = Some(x); } if let Some(x) = out { keep(x) } }
