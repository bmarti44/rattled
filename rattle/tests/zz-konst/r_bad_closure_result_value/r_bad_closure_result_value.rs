// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(dead_code, unused_variables, unproved_code)]
use std::cell::Cell;
use std::fmt::Debug;
use std::marker::PhantomData;
pub type Out<'b> = Box<dyn Debug + 'b>;
pub struct Pt<'b, M: 'b>(pub PhantomData<&'b M>);
pub fn keep<'b, M: Debug + 'b>(m: M) -> Out<'b> { Box::new(m) }
struct Hold<'b, M: Debug + 'b>(M, PhantomData<&'b u8>);
fn open<'b, M: Debug>(it: Hold<'b, M>) -> Out<'b> { keep(it.0) }
fn e<'b, M: Debug, F: Fn() -> Hold<'b, M>>(f: F) -> Out<'b> { open(f()) }
fn longer<'a, 'b>(it: &'a String) -> Out<'b> { e::<'b, &'a String, _>(|| Hold(it, PhantomData)) }
fn main() {
    let kept = { let text = String::from("a string that is gone by now"); longer(&text) };
    let other: Vec<String> = (0..64).map(|it| format!("another string, number {it:>4}")).collect();
    println!("{kept:?} {}", other.len());
}
