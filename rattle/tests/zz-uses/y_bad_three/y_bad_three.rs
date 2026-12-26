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
pub struct Puts<'a: 'c, 'b: 'a, 'c>(pub &'c mut &'a str, pub &'b str);
impl<'a: 'c, 'b: 'a, 'c> Drop for Puts<'a, 'b, 'c> { fn drop(&mut self) { *self.0 = self.1 } }
pub fn f<'a>(x: &'a str) { let mut out = "s"; { let text = String::from(x); let y: &str = &text; let mut p = Puts(&mut out, ""); p.1 = y; } let _ = out.len(); }
