// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(dead_code, unused_variables, unproved_code)]
use std::cell::Cell;
use std::fmt::Debug;
use std::marker::PhantomData;
pub type Out<'b> = Box<dyn Debug + 'b>;
pub struct Pt<'b, M: 'b>(pub PhantomData<&'b M>);
pub fn keep<'b, M: Debug + 'b>(m: M) -> Out<'b> { Box::new(m) }
enum Hold<'b, M: Debug + 'b> { No, Yes(M, PhantomData<&'b u8>) }
fn open<'b, M: Debug>(it: Hold<'b, M>) -> Out<'b> { match it { Hold::Yes(m, _) => keep(m), Hold::No => Box::new(0) } }
fn longer<'a, 'b>(it: &'a String) -> Out<'b> { let f = Hold::<'b, &'a String>::Yes; open(f(it, PhantomData)) }
fn main() {
    let kept = { let text = String::from("a string that is gone by now"); longer(&text) };
    let other: Vec<String> = (0..64).map(|it| format!("another string, number {it:>4}")).collect();
    println!("{kept:?} {}", other.len());
}
