// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub trait It { type I; }
pub struct V<Z>(pub Option<Z>); impl<Z> It for V<Z> { type I = Z; }
pub struct Mp<I, F>(pub Option<I>, pub Option<F>);
pub struct Hold<X: It>(pub Option<X>, pub Option<X::I>);
pub trait Ap<A> { type R; } impl<A, B> Ap<A> for fn(A) -> B { type R = B; }
impl<I: It, F: Ap<I::I>> It for Mp<I, F> { type I = F::R; }
pub fn go<Z>(_: Hold<Mp<V<Z>, fn(Z) -> Z>>) {}
pub fn ret<Z>(p: Hold<Mp<V<Z>, fn(Z) -> Z>>) -> Hold<Mp<V<Z>, fn(Z) -> Z>> { p }
