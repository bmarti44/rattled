// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
use std::fmt::Debug;
use std::cell::Cell;
thread_local! { static KEPT: Cell<Option<Box<dyn Debug>>> = const { Cell::new(None) }; }
pub trait It { type I: Debug; fn get(self) -> Self::I; }
impl<'a> It for &'a str { type I = &'a str; fn get(self) -> &'a str { self } }
pub fn keep<T: Debug + 'static>(x: T) { KEPT.with(|it| it.set(Some(Box::new(x)))) }
pub struct D<M: Debug>(pub Option<M>) where (M, u8): 'static;
impl<M: Debug> Drop for D<M> where (M, u8): 'static { fn drop(&mut self) { if let Some(x) = self.0.take() { keep(x) } } }
pub fn f<'a>(x: &'a str) { let mut d = D(Some("s")); d.0 = Some(x); let e = d; let _g = e; }
