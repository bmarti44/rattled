// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(dead_code, unused_variables, unproved_code)]
use std::cell::Cell;
use std::fmt::Debug;
use std::marker::PhantomData;
pub type Out<'b> = Box<dyn Debug + 'b>;
pub struct Pt<'b, M: 'b>(pub PhantomData<&'b M>);
pub fn keep<'b, M: Debug + 'b>(m: M) -> Out<'b> { Box::new(m) }
trait It { type I; }
impl<A> It for (A,) { type I = A; }
struct Fr<'b, M: It>(PhantomData<Cell<(M, &'b u8)>>);
impl<'b, M: It> Fr<'b, M> where M::I: Debug + 'b { const KEEP: fn(M::I) -> Out<'b> = keep::<'b, M::I>; }
fn longer<'a: 'b, 'b>(it: &'a String) -> Out<'b> { <Fr<'b, (&'a String,)>>::KEEP(it) }
fn main() { println!("{:?}", longer(&String::from("fine"))) }
