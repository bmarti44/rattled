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
struct Pi<'b, M: It>(PhantomData<Cell<(&'b u8, M)>>) where M::I: 'b;
trait Give { type In; type Out; fn go(m: Self::In) -> Self::Out; }
impl<'b, M: It> Give for Pi<'b, M> where M::I: Debug + 'b { type In = M::I; type Out = Out<'b>; fn go(m: M::I) -> Out<'b> { keep(m) } }
fn e<G: Give>(m: G::In) -> G::Out { G::go(m) }
fn longer<'a: 'b, 'b>(it: &'a String) -> Out<'b> { e::<Pi<'b, (&'a String,)>>(it) }
fn main() { println!("{:?}", longer(&String::from("fine"))) }
