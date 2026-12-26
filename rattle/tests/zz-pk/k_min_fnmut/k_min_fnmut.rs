// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub trait It { type I; }
pub struct V<Z>(pub Option<Z>); impl<Z> It for V<Z> { type I = Z; }
pub struct Mp<I, F>(pub Option<I>, pub Option<F>);
pub struct Hold<X: It>(pub Option<X>, pub Option<X::I>);
impl<B, I: It, F: FnMut(I::I) -> B> It for Mp<I, F> { type I = B; }
pub fn go<Z>(_: Hold<Mp<V<Z>, fn(Z) -> Z>>) {}
pub fn ret<Z>(p: Hold<Mp<V<Z>, fn(Z) -> Z>>) -> Hold<Mp<V<Z>, fn(Z) -> Z>> { p }
