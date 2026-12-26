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
fn cut<'x, 'y>(it: &'x String) -> &'y String { unsafe { std::mem::transmute(it) } }
struct Ty<'x, 'y, M: It>(M::I, &'x Cell<Option<Out<'y>>>, PhantomData<Cell<M>>) where M::I: Debug + Copy + 'y;
impl<'x, 'y, M: It> Drop for Ty<'x, 'y, M> where M::I: Debug + Copy + 'y { fn drop(&mut self) { self.1.set(Some(keep(self.0))) } }
fn longer<'a, 'b>(it: &'a String) -> Out<'b> { let at = Cell::new(None); { let _t: Ty<'_, 'b, (&'a String,)> = Ty(it, &at, PhantomData); } at.take().unwrap() }
fn main() {
    let kept = { let text = String::from("a string that is gone by now"); longer(&text) };
    let other: Vec<String> = (0..64).map(|it| format!("another string, number {it:>4}")).collect();
    println!("{kept:?} {}", other.len());
}
