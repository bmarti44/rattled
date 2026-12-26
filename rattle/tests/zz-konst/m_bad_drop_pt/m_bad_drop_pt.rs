// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(dead_code, unused_variables, unproved_code)]
use std::cell::Cell;
use std::fmt::Debug;
use std::marker::PhantomData;
pub type Out<'b> = Box<dyn Debug + 'b>;
pub struct Pt<'b, M: 'b>(pub PhantomData<&'b M>);
pub fn keep<'b, M: Debug + 'b>(m: M) -> Out<'b> { Box::new(m) }
struct Ty<'x, 'y, M: 'y>(&'x String, *const Cell<&'y String>, PhantomData<Cell<(&'y u8, M)>>);
fn cut<'x, 'y>(it: &'x String) -> &'y String { unsafe { std::mem::transmute(it) } }
impl<'x, 'y, M: 'y> Drop for Ty<'x, 'y, M> { fn drop(&mut self) {} }
fn longer<'a, 'b>(it: &'a String) -> Out<'b> { let _t: Ty<'a, 'b, &'a String> = Ty(it, std::ptr::null(), PhantomData); Box::new(0) }
fn main() {
    let kept = { let text = String::from("a string that is gone by now"); longer(&text) };
    let other: Vec<String> = (0..64).map(|it| format!("another string, number {it:>4}")).collect();
    println!("{kept:?} {}", other.len());
}
