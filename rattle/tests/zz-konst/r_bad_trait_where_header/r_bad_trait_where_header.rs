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
trait Plain {}
impl<T> Plain for T {}
trait Go<'b, M: Debug>: Sized where Pw<'b, M>: Plain { fn go(m: M) -> Out<'b> { keep(m) } }
impl<'b, M: Debug> Go<'b, M> for u8 where Pw<'b, M>: Plain {}
fn longer<'a, 'b>(it: &'a String) -> Out<'b> { <u8 as Go<'b, &'a String>>::go(it) }
fn main() {
    let kept = { let text = String::from("a string that is gone by now"); longer(&text) };
    let other: Vec<String> = (0..64).map(|it| format!("another string, number {it:>4}")).collect();
    println!("{kept:?} {}", other.len());
}
