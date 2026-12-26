// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
use std::marker::PhantomData; use std::cell::Cell;
pub trait It { type I; } impl<A> It for (A,) { type I = A; }
pub struct H<M>(pub PhantomData<Cell<M>>); pub trait Da<Z> {}
pub struct Rf<'b, M: It>(pub PhantomData<Cell<&'b M::I>>);
pub struct Rn<'b, M: It>(pub PhantomData<Cell<(u8, M)>>, pub Option<Rf<'b, M>>);
pub struct Pi<'b, M: It>(pub PhantomData<Cell<(M::I, &'b u8)>>) where M::I: 'b;
pub struct Pt<'b, M>(pub PhantomData<Cell<(M, &'b u8)>>) where M: 'b;
mod bad_pi_trait_argument { use super::*; trait Go<'s, 'b, Z> { fn go(x: &'s u8) -> &'b u8; } impl<'s, 'b> Go<'s, 'b, Pi<'b, (&'s u8,)>> for u8 { fn go(x: &'s u8) -> &'b u8 { x } } pub fn f<'a, 'b>(x: &'a u8, _: &'b u8) -> &'b u8 { <u8 as Go<'a, 'b, Pi<'b, (&'a u8,)>>>::go(x) } }
