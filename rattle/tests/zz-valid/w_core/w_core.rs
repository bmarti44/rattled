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
pub struct Dv<'b, M: It>(pub PhantomData<&'b M::I>);
impl<'b, M: It> Default for Dv<'b, M> { fn default() -> Self { Dv(PhantomData) } }
pub fn v12_default<'b, M: It>(_: &'b M::I) -> Dv<'b, M> { Default::default() }
pub fn v13_default<'b>(_: &'b u8) -> Dv<'b, (u8,)> { Default::default() }
pub fn v14_closure<'b, M: It>(x: &Rf<'b, M>) -> usize { let f = || x.clone(); let _y = f(); 0 }
