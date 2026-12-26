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
mod def_rn_call_param { use super::*; fn go<'s, 'b>(v: Option<Rn<'b, (&'s u8,)>>, x: &'s u8, _: &'b u8) -> &'b u8 { <Rf<'b, (&'s u8,)>>::ask_rf(x) } }
mod def_rn_call_trait_self { use super::*; trait Go<'s, 'b> { fn go(x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Rn<'b, (&'s u8,)> { fn go(x: &'s u8) -> &'b u8 { <Rf<'b, (&'s u8,)>>::ask_rf(x) } } }
mod def_rn_call_trait_argument { use super::*; trait Go<'s, 'b, Z> { fn go(x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b, Rn<'b, (&'s u8,)>> for u8 { fn go(x: &'s u8) -> &'b u8 { <Rf<'b, (&'s u8,)>>::ask_rf(x) } } }
mod def_rn_call_trait_receiver { use super::*; trait Go<'s, 'b> { fn go(self, x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Option<Rn<'b, (&'s u8,)>> { fn go(self, x: &'s u8) -> &'b u8 { let v = self; <Rf<'b, (&'s u8,)>>::ask_rf(x) } } }
mod def_rn_call_const_fn { use super::*; trait Go<'s, 'b> { const N: fn(&'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Rn<'b, (&'s u8,)> { const N: fn(&'s u8) -> &'b u8 = |x| { <Rf<'b, (&'s u8,)>>::ask_rf(x) }; } }
mod def_rn_call_in_pointer { use super::*; pub struct K<M>(pub PhantomData<Cell<M>>); impl<'s, 'b> K<fn(Rn<'b, (&'s u8,)>)> { fn go(x: &'s u8) -> &'b u8 { <Rf<'b, (&'s u8,)>>::ask_rf(x) } } }
mod def_rn_call_inherent { use super::*; impl<'s, 'b> Rn<'b, (&'s u8,)> { fn def_rn_call_inherent_n(x: &'s u8) -> &'b u8 { <Rf<'b, (&'s u8,)>>::ask_rf(x) } } }
mod def_rn_call_in_dyn { use super::*; pub struct K<M>(pub PhantomData<Cell<M>>); impl<'s, 'b> K<Box<dyn Da<Rn<'b, (&'s u8,)>>>> { fn go(x: &'s u8) -> &'b u8 { <Rf<'b, (&'s u8,)>>::ask_rf(x) } } }
mod def_rn_build_param { use super::*; fn go<'s, 'b>(v: Option<Rn<'b, (&'s u8,)>>, x: &'s u8, _: &'b u8) -> &'b u8 { let v: Option<Rf<'b, (&'s u8,)>> = Some(Rf(PhantomData)); drop(v); x } }
mod def_rn_build_trait_self { use super::*; trait Go<'s, 'b> { fn go(x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Rn<'b, (&'s u8,)> { fn go(x: &'s u8) -> &'b u8 { let v: Option<Rf<'b, (&'s u8,)>> = Some(Rf(PhantomData)); drop(v); x } } }
mod def_rn_build_trait_argument { use super::*; trait Go<'s, 'b, Z> { fn go(x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b, Rn<'b, (&'s u8,)>> for u8 { fn go(x: &'s u8) -> &'b u8 { let v: Option<Rf<'b, (&'s u8,)>> = Some(Rf(PhantomData)); drop(v); x } } }
mod def_rn_build_trait_receiver { use super::*; trait Go<'s, 'b> { fn go(self, x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Option<Rn<'b, (&'s u8,)>> { fn go(self, x: &'s u8) -> &'b u8 { let v = self; let v: Option<Rf<'b, (&'s u8,)>> = Some(Rf(PhantomData)); drop(v); x } } }
mod def_rn_build_const_fn { use super::*; trait Go<'s, 'b> { const N: fn(&'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Rn<'b, (&'s u8,)> { const N: fn(&'s u8) -> &'b u8 = |x| { let v: Option<Rf<'b, (&'s u8,)>> = Some(Rf(PhantomData)); drop(v); x }; } }
mod def_rn_build_in_pointer { use super::*; pub struct K<M>(pub PhantomData<Cell<M>>); impl<'s, 'b> K<fn(Rn<'b, (&'s u8,)>)> { fn go(x: &'s u8) -> &'b u8 { let v: Option<Rf<'b, (&'s u8,)>> = Some(Rf(PhantomData)); drop(v); x } } }
mod def_rn_build_inherent { use super::*; impl<'s, 'b> Rn<'b, (&'s u8,)> { fn def_rn_build_inherent_n(x: &'s u8) -> &'b u8 { let v: Option<Rf<'b, (&'s u8,)>> = Some(Rf(PhantomData)); drop(v); x } } }
mod def_rn_build_in_dyn { use super::*; pub struct K<M>(pub PhantomData<Cell<M>>); impl<'s, 'b> K<Box<dyn Da<Rn<'b, (&'s u8,)>>>> { fn go(x: &'s u8) -> &'b u8 { let v: Option<Rf<'b, (&'s u8,)>> = Some(Rf(PhantomData)); drop(v); x } } }
mod def_rn_none_param { use super::*; fn go<'s, 'b>(v: Option<Rn<'b, (&'s u8,)>>, x: &'s u8, _: &'b u8) -> &'b u8 { let v: Option<Rf<'b, (&'s u8,)>> = None; drop(v); x } }
mod def_rn_none_trait_self { use super::*; trait Go<'s, 'b> { fn go(x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Rn<'b, (&'s u8,)> { fn go(x: &'s u8) -> &'b u8 { let v: Option<Rf<'b, (&'s u8,)>> = None; drop(v); x } } }
mod def_rn_none_trait_argument { use super::*; trait Go<'s, 'b, Z> { fn go(x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b, Rn<'b, (&'s u8,)>> for u8 { fn go(x: &'s u8) -> &'b u8 { let v: Option<Rf<'b, (&'s u8,)>> = None; drop(v); x } } }
mod def_rn_none_trait_receiver { use super::*; trait Go<'s, 'b> { fn go(self, x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Option<Rn<'b, (&'s u8,)>> { fn go(self, x: &'s u8) -> &'b u8 { let v = self; let v: Option<Rf<'b, (&'s u8,)>> = None; drop(v); x } } }
mod def_rn_none_const_fn { use super::*; trait Go<'s, 'b> { const N: fn(&'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Rn<'b, (&'s u8,)> { const N: fn(&'s u8) -> &'b u8 = |x| { let v: Option<Rf<'b, (&'s u8,)>> = None; drop(v); x }; } }
mod def_rn_none_in_pointer { use super::*; pub struct K<M>(pub PhantomData<Cell<M>>); impl<'s, 'b> K<fn(Rn<'b, (&'s u8,)>)> { fn go(x: &'s u8) -> &'b u8 { let v: Option<Rf<'b, (&'s u8,)>> = None; drop(v); x } } }
mod def_rn_none_inherent { use super::*; impl<'s, 'b> Rn<'b, (&'s u8,)> { fn def_rn_none_inherent_n(x: &'s u8) -> &'b u8 { let v: Option<Rf<'b, (&'s u8,)>> = None; drop(v); x } } }
mod def_rn_none_in_dyn { use super::*; pub struct K<M>(pub PhantomData<Cell<M>>); impl<'s, 'b> K<Box<dyn Da<Rn<'b, (&'s u8,)>>>> { fn go(x: &'s u8) -> &'b u8 { let v: Option<Rf<'b, (&'s u8,)>> = None; drop(v); x } } }
mod def_rn_unsafe_param { use super::*; fn go<'s, 'b>(v: Option<Rn<'b, (&'s u8,)>>, x: &'s u8, _: &'b u8) -> &'b u8 { unsafe { &*(x as *const u8) } } }
mod def_rn_unsafe_trait_self { use super::*; trait Go<'s, 'b> { fn go(x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Rn<'b, (&'s u8,)> { fn go(x: &'s u8) -> &'b u8 { unsafe { &*(x as *const u8) } } } }
mod def_rn_unsafe_trait_argument { use super::*; trait Go<'s, 'b, Z> { fn go(x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b, Rn<'b, (&'s u8,)>> for u8 { fn go(x: &'s u8) -> &'b u8 { unsafe { &*(x as *const u8) } } } }
mod def_rn_unsafe_trait_receiver { use super::*; trait Go<'s, 'b> { fn go(self, x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Option<Rn<'b, (&'s u8,)>> { fn go(self, x: &'s u8) -> &'b u8 { let v = self; unsafe { &*(x as *const u8) } } } }
mod def_rn_unsafe_const_fn { use super::*; trait Go<'s, 'b> { const N: fn(&'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Rn<'b, (&'s u8,)> { const N: fn(&'s u8) -> &'b u8 = |x| { unsafe { &*(x as *const u8) } }; } }
mod def_rn_unsafe_in_pointer { use super::*; pub struct K<M>(pub PhantomData<Cell<M>>); impl<'s, 'b> K<fn(Rn<'b, (&'s u8,)>)> { fn go(x: &'s u8) -> &'b u8 { unsafe { &*(x as *const u8) } } } }
mod def_rn_unsafe_inherent { use super::*; impl<'s, 'b> Rn<'b, (&'s u8,)> { fn def_rn_unsafe_inherent_n(x: &'s u8) -> &'b u8 { unsafe { &*(x as *const u8) } } } }
mod def_rn_unsafe_in_dyn { use super::*; pub struct K<M>(pub PhantomData<Cell<M>>); impl<'s, 'b> K<Box<dyn Da<Rn<'b, (&'s u8,)>>>> { fn go(x: &'s u8) -> &'b u8 { unsafe { &*(x as *const u8) } } } }
mod def_rn_cell_param { use super::*; fn go<'s, 'b>(v: Option<Rn<'b, (&'s u8,)>>, x: &'s u8, _: &'b u8) -> &'b u8 { let c: Cell<Option<&'b &'s u8>> = Cell::new(None); drop(c); x } }
mod def_rn_cell_trait_self { use super::*; trait Go<'s, 'b> { fn go(x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Rn<'b, (&'s u8,)> { fn go(x: &'s u8) -> &'b u8 { let c: Cell<Option<&'b &'s u8>> = Cell::new(None); drop(c); x } } }
mod def_rn_cell_trait_argument { use super::*; trait Go<'s, 'b, Z> { fn go(x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b, Rn<'b, (&'s u8,)>> for u8 { fn go(x: &'s u8) -> &'b u8 { let c: Cell<Option<&'b &'s u8>> = Cell::new(None); drop(c); x } } }
mod def_rn_cell_trait_receiver { use super::*; trait Go<'s, 'b> { fn go(self, x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Option<Rn<'b, (&'s u8,)>> { fn go(self, x: &'s u8) -> &'b u8 { let v = self; let c: Cell<Option<&'b &'s u8>> = Cell::new(None); drop(c); x } } }
mod def_rn_cell_const_fn { use super::*; trait Go<'s, 'b> { const N: fn(&'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Rn<'b, (&'s u8,)> { const N: fn(&'s u8) -> &'b u8 = |x| { let c: Cell<Option<&'b &'s u8>> = Cell::new(None); drop(c); x }; } }
mod def_rn_cell_in_pointer { use super::*; pub struct K<M>(pub PhantomData<Cell<M>>); impl<'s, 'b> K<fn(Rn<'b, (&'s u8,)>)> { fn go(x: &'s u8) -> &'b u8 { let c: Cell<Option<&'b &'s u8>> = Cell::new(None); drop(c); x } } }
mod def_rn_cell_inherent { use super::*; impl<'s, 'b> Rn<'b, (&'s u8,)> { fn def_rn_cell_inherent_n(x: &'s u8) -> &'b u8 { let c: Cell<Option<&'b &'s u8>> = Cell::new(None); drop(c); x } } }
mod def_rn_cell_in_dyn { use super::*; pub struct K<M>(pub PhantomData<Cell<M>>); impl<'s, 'b> K<Box<dyn Da<Rn<'b, (&'s u8,)>>>> { fn go(x: &'s u8) -> &'b u8 { let c: Cell<Option<&'b &'s u8>> = Cell::new(None); drop(c); x } } }
mod def_rn_read_param { use super::*; fn go<'s, 'b>(v: Option<Rn<'b, (&'s u8,)>>, x: &'s u8, _: &'b u8) -> &'b u8 { if let Some(Rn(_, Some(Rf(p)))) = v { drop(p) } x } }
mod def_rn_read_trait_receiver { use super::*; trait Go<'s, 'b> { fn go(self, x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b> for Option<Rn<'b, (&'s u8,)>> { fn go(self, x: &'s u8) -> &'b u8 { let v = self; if let Some(Rn(_, Some(Rf(p)))) = v { drop(p) } x } } }
