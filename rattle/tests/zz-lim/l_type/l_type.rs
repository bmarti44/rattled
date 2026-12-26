// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
use std::marker::PhantomData;
pub trait It { type I; }
impl<A> It for (A,) { type I = A; }
pub struct R<'b, M: It>(pub PhantomData<&'b M::I>);
pub trait T<Z> { fn has(&self) -> usize; }
impl<'x, 'y> T<&'x u8> for R<'y, (&'x u8,)> { fn has(&self) -> usize { 1 } }
pub fn go<'a: 'b, 'b>(r: R<'b, (&'a u8,)>) -> usize { let x: &dyn T<&'a u8> = &r; x.has() }
