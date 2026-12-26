// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
use std::marker::PhantomData;
pub trait It { type I; }
impl<A> It for (A,) { type I = A; }
pub struct R<'b, M: It>(pub PhantomData<&'b M::I>);
pub trait T<'x> { fn has(&self) -> usize; }
impl<'x> T<'x> for R<'x, (&'x u8,)> { fn has(&self) -> usize { 1 } }
pub fn go<'b>(r: R<'b, (&'b u8,)>) -> usize { let x: &dyn T<'b> = &r; x.has() }
