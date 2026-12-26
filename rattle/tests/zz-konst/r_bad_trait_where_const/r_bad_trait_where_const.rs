// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(dead_code, unused_variables, unproved_code)]
use std::cell::Cell;
use std::fmt::Debug;
use std::marker::PhantomData;
pub type Out<'b> = Box<dyn Debug + 'b>;
pub struct Pt<'b, M: 'b>(pub PhantomData<&'b M>);
pub fn keep<'b, M: Debug + 'b>(m: M) -> Out<'b> { Box::new(m) }
impl<'b, M: Debug + 'b> Pt<'b, M> { const KEEP: fn(M) -> Out<'b> = keep::<'b, M>; fn kept(m: M) -> Out<'b> { keep(m) } }
trait Plain {}
impl<T> Plain for T {}
trait Go<'b, M> { const GO: fn(M) -> Out<'b>; }
impl<'b, M: Debug> Go<'b, M> for u8 where Pt<'b, M>: Plain { const GO: fn(M) -> Out<'b> = <Pt<'b, M>>::KEEP; }
fn longer<'a, 'b>(it: &'a String) -> Out<'b> { <u8 as Go<'b, &'a String>>::GO(it) }
fn main() {
    let kept = { let text = String::from("a string that is gone by now"); longer(&text) };
    let other: Vec<String> = (0..64).map(|it| format!("another string, number {it:>4}")).collect();
    println!("{kept:?} {}", other.len());
}
