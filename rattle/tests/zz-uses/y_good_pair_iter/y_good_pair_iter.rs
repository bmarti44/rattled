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
pub struct D<M: Copy + Debug>(pub M) where (M, u8): 'static;
impl<M: Copy + Debug> Clone for D<M> where (M, u8): 'static { fn clone(&self) -> Self { D(self.0) } }
impl<M: Copy + Debug> Copy for D<M> where (M, u8): 'static {}
impl<M: Copy + Debug> Wrong for D<M> where (M, u8): 'static { fn wrong(&self) { keep(self.0) } }
impl<M: Copy + Debug> Iterator for D<M> where (M, u8): 'static { type Item = u8; fn next(&mut self) -> Option<u8> { keep(self.0); None } }
pub fn f<'a>(x: &'static str) { let mut d = D("s"); d.0 = x; for _ in d {} }
