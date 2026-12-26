// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(dead_code, unused_variables, unproved_code)]
use std::cell::Cell;
use std::fmt::Debug;
use std::marker::PhantomData;
pub type Out<'b> = Box<dyn Debug + 'b>;
pub struct Pt<'b, M: 'b>(pub PhantomData<&'b M>);
pub fn keep<'b, M: Debug + 'b>(m: M) -> Out<'b> { Box::new(m) }
struct Fr<M>(PhantomData<Cell<M>>);
trait Da<Z> {}
fn cut<'x, 'y>(it: &'x String) -> &'y String { unsafe { std::mem::transmute(it) } }
trait Go { type In; type Give; const GO: fn(Self::In) -> Self::Give; fn go(it: Self::In) -> Self::Give; fn held(&self, it: Self::In) -> Self::Give; }
impl<'x, 'y> Go for Fr<for<'q> fn(&'q u8, &'y &'x String)> { type In = &'x String; type Give = &'y String; const GO: fn(&'x String) -> &'y String = cut; fn go(it: &'x String) -> &'y String { cut(it) } fn held(&self, it: &'x String) -> &'y String { cut(it) } }
fn all<G: Go>(it: G::In) -> G::Give { G::go(it) }
fn longer<'a, 'b>(it: &'a String) -> Out<'b> { Box::new(all::<Fr<for<'q> fn(&'q u8, &'b &'a String)>>(it)) }
fn main() {
    let kept = { let text = String::from("a string that is gone by now"); longer(&text) };
    let other: Vec<String> = (0..64).map(|it| format!("another string, number {it:>4}")).collect();
    println!("{kept:?} {}", other.len());
}
