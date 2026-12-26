#![allow(unproved_code)]
// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
use std::cell::Cell;
use std::marker::PhantomData;
pub trait It { type I; }
impl<A> It for (A,) { type I = A; }
pub struct Rf<'b, M: It>(pub &'b M::I);
impl<'b, M: It> Clone for Rf<'b, M> { fn clone(&self) -> Self { Rf(self.0) } }
impl<'b, M: It> Rf<'b, M> { pub fn get(&self) -> &'b M::I { self.0 } pub fn make(x: &'b M::I) -> Self { Rf(x) } }
pub fn v01_method<'b, M: It>(x: &Rf<'b, M>) -> Rf<'b, M> { x.clone() }
pub fn v02_inherent<'b, M: It>(x: &Rf<'b, M>) -> &'b M::I { x.get() }
pub fn v03_local(x: &u8) -> u8 { let y = Rf::<(&u8,)>::make(&x); **y.clone().get() }
pub trait Vi { fn go<'b, M: It>(&self, x: &Rf<'b, M>) -> usize; }
impl Vi for u8 { fn go<'b, M: It>(&self, x: &Rf<'b, M>) -> usize { let _y = x.clone(); 0 } }
impl Vi for u16 { fn go<'b, M: It>(&self, x: &Rf<'b, M>) -> usize { let _y = x.get(); 0 } }
pub fn v04_generic<T: Clone>(x: &T) -> T { x.clone() }
pub fn v05_through<'b, 's>(x: &Rf<'b, (&'s u8,)>) -> Rf<'b, (&'s u8,)> { v04_generic(x) }
pub fn v06_boxed<'b, M: It>(x: Rf<'b, M>) -> Vec<Rf<'b, M>> { vec![x.clone(), x] }
pub struct Out<'b, M: It> { pub a: Rf<'b, M>, pub b: Option<Box<Out<'b, M>>> }
impl<'b, M: It> Clone for Out<'b, M> { fn clone(&self) -> Self { Out { a: self.a.clone(), b: self.b.clone() } } }
impl<'b, M: It> Iterator for Out<'b, M> { type Item = Rf<'b, M>; fn next(&mut self) -> Option<Rf<'b, M>> { Some(self.a.clone()) } }
pub fn v07_iter<'b, M: It>(x: Out<'b, M>) -> usize { x.take(3).count() }
pub fn v08_iter<'b>(x: Out<'b, (&'b str,)>) -> usize { x.map(|it| it.get().len()).take(3).sum() }
impl<'b, M: It> Drop for Held<'b, M> { fn drop(&mut self) {} }
pub struct Held<'b, M: It>(pub &'b M::I, pub Cell<u8>);
pub fn v10_drop<'b, M: It>(x: &'b M::I) { let _h = Held::<M>(x, Cell::new(1)); }
pub fn v11_drop(x: &u8) { let y = 1u8; let _h = Held::<(&u8,)>(&x, Cell::new(y)); }
pub struct Dv<'b, M: It>(pub PhantomData<&'b M::I>);
impl<'b, M: It> Default for Dv<'b, M> { fn default() -> Self { Dv(PhantomData) } }
pub fn v12_default<'b, M: It>(_: &'b M::I) -> Dv<'b, M> { Default::default() }
pub fn v13_default<'b>(_: &'b u8) -> Dv<'b, (u8,)> { Default::default() }
pub fn v14_closure<'b, M: It>(x: &Rf<'b, M>) -> usize { let f = || x.clone(); let _y = f(); 0 }
pub async fn v15_async<'b, M: It>(x: Rf<'b, M>) -> Rf<'b, M> { x.clone() }
pub fn v16_impl<'b, M: It + 'b>(x: Rf<'b, M>) -> impl Iterator<Item = Rf<'b, M>> + use<'b, M> { Some(x).into_iter() }
unsafe impl<'b, M: It> Send for Dv<'b, M> {}
pub struct Uses<'b, M: It>(pub Dv<'b, M>);
pub fn is_send<T: Send>(_: T) {}
pub fn v17_send<'b, M: It>(x: Uses<'b, M>) { is_send(x) }
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Der<'b, M: It>(pub &'b M::I) where M::I: Clone + Copy + PartialEq + std::fmt::Debug;
