// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
use std::marker::PhantomData;
pub trait It { type I; }
impl<A> It for (A,) { type I = A; }
pub struct R<'b, M: It>(pub PhantomData<&'b M::I>);
pub trait T<'x> { fn has(&self) -> usize; }
impl<'x, 'y> T<'x> for R<'y, (&'x u8,)> { fn has(&self) -> usize { 1 } }
pub fn passes<'x>(it: &impl T<'x>) -> usize { it.has() }
pub fn go<'a: 'b, 'b>(r: R<'b, (&'a u8,)>) -> usize { passes(&r) }
