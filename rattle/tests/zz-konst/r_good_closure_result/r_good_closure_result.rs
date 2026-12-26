// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(dead_code, unused_variables, unproved_code)]
use std::cell::Cell;
use std::fmt::Debug;
use std::marker::PhantomData;
pub type Out<'b> = Box<dyn Debug + 'b>;
pub struct Pt<'b, M: 'b>(pub PhantomData<&'b M>);
pub fn keep<'b, M: Debug + 'b>(m: M) -> Out<'b> { Box::new(m) }
struct Pw<'b, M: 'b>(PhantomData<Cell<(&'b u8, M)>>);
fn e<'b, M: Debug, F: Fn() -> Option<Pw<'b, M>>>(_: F, m: M) -> Out<'b> { keep(m) }
fn longer<'a: 'b, 'b>(it: &'a String) -> Out<'b> { e::<'b, &'a String, _>(|| None, it) }
fn main() { println!("{:?}", longer(&String::from("fine"))) }
