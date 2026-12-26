#![allow(unproved_code)]
// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
use std::cell::Cell;
use std::fmt::Debug;
use std::marker::PhantomData;
pub trait It { type I; }
impl<A> It for (A,) { type I = A; }
pub struct R<'b, M: It>(pub PhantomData<&'b M::I>);
pub struct W<'b, M: It>(pub PhantomData<(&'b u8, M)>) where M::I: 'b;
pub struct C<'b, M: It>(pub PhantomData<Cell<&'b M::I>>);
pub struct S<M: It>(pub PhantomData<M>) where M::I: 'static;
pub trait Has { fn has(&self) -> usize; }
impl<'b, M: It> Has for R<'b, M> { fn has(&self) -> usize { 1 } }
impl<'b, M: It> Has for W<'b, M> where M::I: 'b { fn has(&self) -> usize { 2 } }
impl<'b, M: It> Has for C<'b, M> { fn has(&self) -> usize { 3 } }
impl<M: It> Has for S<M> where M::I: 'static { fn has(&self) -> usize { 4 } }
pub trait No {}
impl<'b, M: It> No for R<'b, M> {}
pub trait Two<'x, 'y> { fn two(&self) -> usize; }
impl<'x, 'y> Two<'x, 'y> for R<'y, (&'x u8,)> { fn two(&self) -> usize { 5 } }
pub trait TwoNo<'x, 'y> {}
impl<'x, 'y> TwoNo<'x, 'y> for R<'y, (&'x u8,)> {}
pub trait One<'x> { fn one(&self) -> usize; }
impl<'x, 'y> One<'x> for R<'y, (&'x u8,)> { fn one(&self) -> usize { 6 } }
pub fn takes(x: &dyn Has) -> usize { x.has() }
pub fn d01_lifetimes<'a: 'b, 'b>(_: &'a u8, _: &'b u8) -> usize { let r: R<'b, (&'a u8,)> = R(PhantomData); takes(&r) }
pub fn d02_written<'a: 'b, 'b>(_: &'a u8, _: &'b u8) -> usize { let r: W<'b, (&'a u8,)> = W(PhantomData); takes(&r) }
pub fn d03_cell<'a: 'b, 'b>(_: &'a u8, _: &'b u8) -> usize { let r: C<'b, (&'a u8,)> = C(PhantomData); takes(&r) }
pub fn d04_static() -> usize { let r: S<(&'static u8,)> = S(PhantomData); takes(&r) }
pub fn d05_generic<'b, M: It>(r: R<'b, M>) -> usize { takes(&r) }
pub fn d06_generic_box<'b, M: It + 'b>(r: R<'b, M>) -> Box<dyn Has + 'b> { Box::new(r) }
pub fn d07_no_members<'b, M: It>(r: R<'b, M>) { let _x: &dyn No = &r; }
pub fn d08_two<'a: 'b, 'b>(_: &'a u8, _: &'b u8) -> usize { let r: R<'b, (&'a u8,)> = R(PhantomData); let x: &dyn Two<'a, 'b> = &r; x.two() }
pub fn d09_two_no<'a: 'b, 'b>(_: &'a u8, _: &'b u8) { let r: R<'b, (&'a u8,)> = R(PhantomData); let _x: &dyn TwoNo<'a, 'b> = &r; }
pub fn d10_one<'a: 'b, 'b>(_: &'a u8, _: &'b u8) -> usize { let r: R<'b, (&'a u8,)> = R(PhantomData); let x: &dyn One<'a> = &r; x.one() }
pub fn d11_local(x: &u8) -> usize { let y = 1u8; let _z = &y; let r: R<'_, (&u8,)> = R(PhantomData::<&&u8>); let _w = x; takes(&r) }
pub struct Li<'b, M: It>(pub &'b M::I, pub u8);
impl<'b, M: It> Iterator for Li<'b, M> { type Item = &'b M::I; fn next(&mut self) -> Option<&'b M::I> { if self.1 == 0 { None } else { self.1 -= 1; Some(self.0) } } }
pub fn d12_iterator<'a>(x: &'a u8) -> usize { let y = x; let l: Li<'_, (&'a u8,)> = Li(&y, 3); let b: Box<dyn Iterator<Item = &&'a u8> + '_> = Box::new(l); b.count() }
pub fn d13_iterator_generic<'b, M: It>(x: Li<'b, M>) -> usize where M: 'b { let b: Box<dyn Iterator<Item = &'b M::I> + 'b> = Box::new(x); b.count() }
impl<'b, M: It> Debug for R<'b, M> { fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result { f.write_str("R") } }
pub fn d14_debug<'a: 'b, 'b>(_: &'a u8, _: &'b u8) -> String { let r: R<'b, (&'a u8,)> = R(PhantomData); format!("{:?}", r) }
pub fn d15_plain_two<'a: 'b, 'b>(r: Pl<'a, 'b>) -> usize { let x: &dyn Two<'a, 'b> = &r; x.two() }
pub struct Pl<'x, 'y>(pub PhantomData<&'y &'x u8>);
impl<'x, 'y> Two<'x, 'y> for Pl<'x, 'y> { fn two(&self) -> usize { 7 } }
