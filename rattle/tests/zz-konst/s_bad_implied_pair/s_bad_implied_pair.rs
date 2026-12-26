// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(dead_code, unused_variables, unproved_code)]
use std::cell::Cell;
use std::fmt::Debug;
use std::marker::PhantomData;
pub type Out<'b> = Box<dyn Debug + 'b>;
pub struct Pt<'b, M: 'b>(pub PhantomData<&'b M>);
pub fn keep<'b, M: Debug + 'b>(m: M) -> Out<'b> { Box::new(m) }
fn cut<'x, 'y>(it: &'x String) -> &'y String { unsafe { std::mem::transmute(it) } }
struct Two<'x: 'y, 'y>(PhantomData<(Cell<&'x u8>, Cell<&'y u8>)>);
impl<'x, 'y> Two<'x, 'y> { const CUT: fn(&'x String) -> &'y String = cut; }
fn longer<'a, 'b>(it: &'a String) -> Out<'b> { Box::new(<Two<'a, 'b>>::CUT(it)) }
fn main() {
    let kept = { let text = String::from("a string that is gone by now"); longer(&text) };
    let other: Vec<String> = (0..64).map(|it| format!("another string, number {it:>4}")).collect();
    println!("{kept:?} {}", other.len());
}
