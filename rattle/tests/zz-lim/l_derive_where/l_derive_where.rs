// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
use std::marker::PhantomData;
pub trait It { type I; }
impl<A> It for (A,) { type I = A; }
pub struct R<'b, M: It>(pub PhantomData<&'b M::I>);
#[derive(Clone, Copy, Default)]
pub struct D<'b, M: It>(pub PhantomData<&'b M::I>) where M::I: 'b;
