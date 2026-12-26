// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(dead_code, unused_variables, unproved_code)]
use std::fmt::Debug;
use std::marker::PhantomData;
pub type Out<'b> = Box<dyn Debug + 'b>;
pub struct Pt<'b, M: 'b>(pub PhantomData<&'b M>);
pub struct Mark<M>(PhantomData<M>);
trait Da<Z> {}
trait Text { fn text(&self) -> *const String; }
impl<'a> Text for &'a String { fn text(&self) -> *const String { *self as *const String } }
fn cut<'y, M: Text>(m: M) -> &'y String { unsafe { &*m.text() } }
fn go<'y, M: Text>(_: Option<for<'q> fn(&'q u8, &'y M)>, m: M) -> &'y String { cut(m) }
fn mid<'b, M: Text>(m: M) -> &'b String { go(None::<for<'q> fn(&'q u8, &'b M)>, m) }
fn main() { let kept = { let text = String::from("a string that is gone by now"); mid(&text) }; println!("{kept:?}"); }
