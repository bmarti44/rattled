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
pub struct Tell<M: Copy, F: Fn(M)>(pub M, pub F);
impl<M: Copy, F: Fn(M)> Tell<M, F> { pub fn tell(&self) { (self.1)(self.0) } }
pub fn long(x: &'static str) { keep(x) }
pub fn any(_: &str) {}
pub fn f<'a>(x: &'static str) { let mut both = [Tell("s", long as fn(&'static str)), Tell(x, any as fn(&'static str))];{ let [l, r] = &mut both; std::mem::swap(&mut l.0, &mut r.0); } both[0].tell(); }
