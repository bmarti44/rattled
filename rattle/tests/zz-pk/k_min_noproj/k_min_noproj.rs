// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub trait It { type I; }
pub struct Mp<F>(pub Option<F>);
impl<B, F: FnMut() -> B> It for Mp<F> { type I = B; }
pub struct Hold<X: It>(pub Option<X>, pub Option<X::I>);
pub fn go<Z>(_: Hold<Mp<fn() -> Z>>) {}
pub fn ret<Z>(p: Hold<Mp<fn() -> Z>>) -> Hold<Mp<fn() -> Z>> { p }
