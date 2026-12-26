// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(dead_code, unused_variables, unproved_code)]
use std::cell::Cell;
use std::fmt::Debug;
use std::marker::PhantomData;
pub type Out<'b> = Box<dyn Debug + 'b>;
pub struct Pt<'b, M: 'b>(pub PhantomData<&'b M>);
pub fn keep<'b, M: Debug + 'b>(m: M) -> Out<'b> { Box::new(m) }
fn kb<'x: 'b, 'b>(m: &'x String) -> Out<'b> { Box::new(m) }
impl<'x: 'b, 'b> Pt<'b, &'x String> { const KEEP: fn(&'x String) -> Out<'b> = kb::<'x, 'b>; fn kept(m: &'x String) -> Out<'b> { kb(m) } fn held(&self, m: &'x String) -> Out<'b> { kb(m) } }
fn longer<'a: 'b, 'b>(it: &'a String) -> Out<'b> { let f: fn(&'a String) -> Out<'b> = <Pt<'b, &'a String>>::KEEP; f(it) }
fn main() { println!("{:?}", longer(&String::from("fine"))) }
