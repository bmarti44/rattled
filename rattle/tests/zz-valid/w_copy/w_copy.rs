#![allow(unproved_code)]
// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
use std::marker::PhantomData;
pub trait It { type I; }
impl<A> It for (A,) { type I = A; }
pub struct A1<'b, M: It>(pub PhantomData<&'b M::I>);
impl<'b, M: It> Clone for A1<'b, M> { fn clone(&self) -> Self { *self } }
impl<'b, M: It> Copy for A1<'b, M> {}
pub trait Key: Clone {}
pub struct A2<'b, M: It>(pub PhantomData<&'b M::I>);
impl<'b, M: It> Clone for A2<'b, M> { fn clone(&self) -> Self { todo!() } }
impl<'b, M: It> Key for A2<'b, M> {}
pub trait Low {}
pub trait High: Low {}
impl<'b, M: It> Low for A2<'b, M> {}
impl<'b, M: It> High for A2<'b, M> {}
impl<'b, M: It> PartialEq for A2<'b, M> { fn eq(&self, _: &Self) -> bool { true } }
impl<'b, M: It> Eq for A2<'b, M> {}
#[derive(Clone, Copy)]
pub struct A3<'b, M: It>(pub PhantomData<&'b M::I>);
#[derive(PartialEq, Eq)]
pub struct A4<'b, M: It>(pub PhantomData<&'b M::I>);
pub struct A5<M: It>(pub PhantomData<M>) where M::I: 'static;
impl<M: It> Clone for A5<M> where M::I: 'static { fn clone(&self) -> Self { *self } }
impl<M: It> Copy for A5<M> where M::I: 'static {}
pub fn high<T: High>(_: &T) {}
pub fn uses<'b, M: It>(x: A2<'b, M>) { high(&x) }
