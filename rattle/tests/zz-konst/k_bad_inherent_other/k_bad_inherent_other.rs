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
struct W<'a, 'b>(PhantomData<(Cell<&'a u8>, Cell<&'b u8>)>);
impl<'a, 'b> W<'a, 'b> { const K: fn(&'a String) -> Out<'b> = <Pt<'b, &'a String>>::KEEP; }
fn longer<'a, 'b>(it: &'a String) -> Out<'b> { <W<'a, 'b>>::K(it) }
fn main() {
    let kept = { let text = String::from("a string that is gone by now"); longer(&text) };
    let other: Vec<String> = (0..64).map(|it| format!("another string, number {it:>4}")).collect();
    println!("{kept:?} {}", other.len());
}
