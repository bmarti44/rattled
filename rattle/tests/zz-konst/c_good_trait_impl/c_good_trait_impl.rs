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
trait Keep<'x, 'b> { const KEEP: fn(&'x String) -> Out<'b>; }
impl<'x: 'b, 'b> Keep<'x, 'b> for () { const KEEP: fn(&'x String) -> Out<'b> = kb::<'x, 'b>; }
fn longer<'a: 'b, 'b>(it: &'a String) -> Out<'b> { <() as Keep<'a, 'b>>::KEEP(it) }
fn main() { println!("{:?}", longer(&String::from("fine"))) }
