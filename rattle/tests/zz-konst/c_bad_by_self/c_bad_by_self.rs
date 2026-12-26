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
impl<'x: 'b, 'b> Pt<'b, &'x String> { const KEEP: fn(&'x String) -> Out<'b> = kb::<'x, 'b>; fn by_self(m: &'x String) -> Out<'b> { Self::KEEP(m) } fn kept(m: &'x String) -> Out<'b> { kb(m) } fn held(&self, m: &'x String) -> Out<'b> { kb(m) } }
fn longer<'a, 'b>(it: &'a String) -> Out<'b> { <Pt<'b, &'a String>>::by_self(it) }
fn main() {
    let kept = { let text = String::from("a string that is gone by now"); longer(&text) };
    let other: Vec<String> = (0..64).map(|it| format!("another string, number {it:>4}")).collect();
    println!("{kept:?} {}", other.len());
}
