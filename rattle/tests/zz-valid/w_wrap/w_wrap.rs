#![allow(unproved_code)]
// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
pub trait It { type I; }
impl<A> It for (A,) { type I = A; }
pub struct R<'b, M: It>(pub &'b M::I);
pub struct O1<'b, M: It>(pub R<'b, M>, pub Vec<u8>);
pub struct O2<'b, M: It>(pub R<'b, M>, pub Vec<M::I>);
pub struct O3<'b, M: It>(pub O2<'b, M>, pub Option<M>);
pub enum O4<'b, M: It> { A(O3<'b, M>), B(Box<O4<'b, M>>), C }
pub struct O5<'b, M: It> { pub a: Vec<R<'b, M>>, pub b: Box<dyn Fn(R<'b, M>) + 'b> }
pub struct K<M: It>(pub Vec<M::I>) where M::I: 'static;
pub struct O6<M: It>(pub K<M>, pub Vec<u8>) where M::I: 'static;
pub struct O7<M: It<I: 'static>>(pub K<M>, pub Vec<u8>);
pub struct O8<'a>(pub K<(&'static u8,)>, pub &'a u8);
pub fn drops<'b, M: It>(_: O4<'b, M>, _: O5<'b, M>) {}
pub fn lasts<M: It>(_: O6<M>) where M::I: 'static {}
