// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(dead_code, unused_variables, unproved_code)]
use std::cell::Cell;
use std::fmt::Debug;
use std::marker::PhantomData;
pub type Out<'b> = Box<dyn Debug + 'b>;
pub struct Pt<'b, M: 'b>(pub PhantomData<&'b M>);
pub fn keep<'b, M: Debug + 'b>(m: M) -> Out<'b> { Box::new(m) }
trait Give { type In; type Out; const GO: fn(Self::In) -> Self::Out; }
impl<'b, M: Debug + 'b> Give for Pt<'b, M> { type In = M; type Out = Out<'b>; const GO: fn(M) -> Out<'b> = keep::<'b, M>; }
fn e<G: Give>(m: G::In) -> G::Out { G::GO(m) }
fn longer<'a, 'b>(it: &'a String) -> Out<'b> { e::<Pt<'b, &'a String>>(it) }
fn main() {
    let kept = { let text = String::from("a string that is gone by now"); longer(&text) };
    let other: Vec<String> = (0..64).map(|it| format!("another string, number {it:>4}")).collect();
    println!("{kept:?} {}", other.len());
}
