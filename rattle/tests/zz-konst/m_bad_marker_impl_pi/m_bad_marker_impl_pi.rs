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
struct Ty<'y, M: It>(PhantomData<Cell<(&'y u8, M)>>) where M::I: 'y;
fn cut<'x, 'y>(it: &'x String) -> &'y String { unsafe { std::mem::transmute(it) } }
unsafe trait Cuts<'x, 'y> {}
unsafe impl<'x, 'y> Cuts<'x, 'y> for Ty<'y, (&'x String,)> {}
struct Fr<Q>(PhantomData<Cell<Q>>);
trait Go<'x, 'y> { fn go(it: &'x String) -> &'y String; }
impl<'x, 'y, Q: Cuts<'x, 'y>> Go<'x, 'y> for Fr<Q> { fn go(it: &'x String) -> &'y String { cut(it) } }
fn longer<'a, 'b>(it: &'a String) -> Out<'b> { Box::new(<Fr<Ty<'b, (&'a String,)>> as Go<'a, 'b>>::go(it)) }
fn main() {
    let kept = { let text = String::from("a string that is gone by now"); longer(&text) };
    let other: Vec<String> = (0..64).map(|it| format!("another string, number {it:>4}")).collect();
    println!("{kept:?} {}", other.len());
}
