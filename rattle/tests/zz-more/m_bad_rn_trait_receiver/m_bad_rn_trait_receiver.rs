// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
use std::marker::PhantomData; use std::cell::Cell;
pub trait It { type I; } impl<A> It for (A,) { type I = A; }
pub struct H<M>(pub PhantomData<Cell<M>>); pub trait Da<Z> {}
pub struct Rf<'b, M: It>(pub PhantomData<Cell<&'b M::I>>);
pub struct Rn<'b, M: It>(pub PhantomData<Cell<(u8, M)>>, pub Option<Rf<'b, M>>);
pub struct Pi<'b, M: It>(pub PhantomData<Cell<(M::I, &'b u8)>>) where M::I: 'b;
pub struct Pt<'b, M>(pub PhantomData<Cell<(M, &'b u8)>>) where M: 'b;
impl<'s, 'b> Rf<'b, (&'s u8,)> { pub fn ask_rf(x: &'s u8) -> &'b u8 { x } }
impl<'s, 'b> Pt<'b, &'s u8> { pub fn ask_pt(x: &'s u8) -> &'b u8 { x } }
impl<'s, 'b> Pi<'b, (&'s u8,)> { pub fn ask_pi(x: &'s u8) -> &'b u8 { x } }
mod bad_rn_call_trait_receiver { use super::*; trait Go<'s, 'b> { fn go(self, x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Option<Rn<'b, (&'s u8,)>> { fn go(self, x: &'s u8) -> &'b u8 { let v = self; <Rf<'b, (&'s u8,)>>::ask_rf(x) } } pub fn f<'a, 'b>(x: &'a u8, y: &'b u8) -> &'b u8 { Go::<'a, 'b>::go(None::<Rn<'b, (&'a u8,)>>, x) } }
mod bad_rn_build_trait_receiver { use super::*; trait Go<'s, 'b> { fn go(self, x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Option<Rn<'b, (&'s u8,)>> { fn go(self, x: &'s u8) -> &'b u8 { let v = self; let v: Option<Rf<'b, (&'s u8,)>> = Some(Rf(PhantomData)); drop(v); x } } pub fn f<'a, 'b>(x: &'a u8, y: &'b u8) -> &'b u8 { Go::<'a, 'b>::go(None::<Rn<'b, (&'a u8,)>>, x) } }
mod bad_rn_none_trait_receiver { use super::*; trait Go<'s, 'b> { fn go(self, x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Option<Rn<'b, (&'s u8,)>> { fn go(self, x: &'s u8) -> &'b u8 { let v = self; let v: Option<Rf<'b, (&'s u8,)>> = None; drop(v); x } } pub fn f<'a, 'b>(x: &'a u8, y: &'b u8) -> &'b u8 { Go::<'a, 'b>::go(None::<Rn<'b, (&'a u8,)>>, x) } }
mod bad_rn_unsafe_trait_receiver { use super::*; trait Go<'s, 'b> { fn go(self, x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Option<Rn<'b, (&'s u8,)>> { fn go(self, x: &'s u8) -> &'b u8 { let v = self; unsafe { &*(x as *const u8) } } } pub fn f<'a, 'b>(x: &'a u8, y: &'b u8) -> &'b u8 { Go::<'a, 'b>::go(None::<Rn<'b, (&'a u8,)>>, x) } }
mod bad_rn_cell_trait_receiver { use super::*; trait Go<'s, 'b> { fn go(self, x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Option<Rn<'b, (&'s u8,)>> { fn go(self, x: &'s u8) -> &'b u8 { let v = self; let c: Cell<Option<&'b &'s u8>> = Cell::new(None); drop(c); x } } pub fn f<'a, 'b>(x: &'a u8, y: &'b u8) -> &'b u8 { Go::<'a, 'b>::go(None::<Rn<'b, (&'a u8,)>>, x) } }
mod bad_rn_read_trait_receiver { use super::*; trait Go<'s, 'b> { fn go(self, x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Option<Rn<'b, (&'s u8,)>> { fn go(self, x: &'s u8) -> &'b u8 { let v = self; if let Some(Rn(_, Some(Rf(p)))) = v { drop(p) } x } } pub fn f<'a, 'b>(x: &'a u8, y: &'b u8) -> &'b u8 { Go::<'a, 'b>::go(None::<Rn<'b, (&'a u8,)>>, x) } }
