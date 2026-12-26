#![allow(unproved_code)]
#![allow(warnings)]
use std::marker::PhantomData; use std::cell::Cell;
pub trait It { type I; } impl<A> It for (A,) { type I = A; }
pub trait Tr { type In; type Out; fn go(x: Self::In) -> Self::Out; }
pub trait Tq<'b, 's> { fn go(_: Option<Self>, x: &'s u8) -> &'b u8 where Self: Sized; }
mod inferred_parameter { use super::*; pub struct Sf<'b, M: It>(pub Option<&'b M::I>); pub fn go<'b, 's>(_: Option<Sf<'b, (&'s u8,)>>, x: &'s u8) -> &'b u8 { x } }
mod inferred_value { use super::*; pub struct Sf<'b, M: It>(pub Option<&'b M::I>); pub fn go<'b, 's>(_: Sf<'b, (&'s u8,)>, x: &'s u8) -> &'b u8 { x } }
mod inferred_result { use super::*; pub struct Sf<'b, M: It>(pub Option<&'b M::I>); pub fn go<'b, 's>(x: &'s u8) -> (&'b u8, Option<Sf<'b, (&'s u8,)>>) { (x, None) } }
mod inferred_method { use super::*; pub struct Sf<'b, M: It>(pub Option<&'b M::I>); impl<'b, 's> Sf<'b, (&'s u8,)> { pub fn go(&self, x: &'s u8) -> &'b u8 { x } } }
mod inferred_inherent { use super::*; pub struct Sf<'b, M: It>(pub Option<&'b M::I>); impl<'b, 's> Sf<'b, (&'s u8,)> { pub fn go(x: &'s u8) -> &'b u8 { x } } }
mod inferred_inherent_option { use super::*; pub struct Sf<'b, M: It>(pub Option<&'b M::I>); impl<'b, 's> Sf<'b, (&'s u8,)> { pub fn go(_: Option<Self>, x: &'s u8) -> &'b u8 { x } } }
mod inferred_trait_self { use super::*; pub struct Sf<'b, M: It>(pub Option<&'b M::I>); impl<'b, 's> Tr for Sf<'b, (&'s u8,)> { type In = &'s u8; type Out = &'b u8; fn go(x: &'s u8) -> &'b u8 { x } } }
mod inferred_trait_option { use super::*; pub struct Sf<'b, M: It>(pub Option<&'b M::I>); impl<'b, 's> Tq<'b, 's> for Sf<'b, (&'s u8,)> { fn go(_: Option<Self>, x: &'s u8) -> &'b u8 { x } } }
mod inferred_generic { use super::*; pub struct Sf<'b, M: It>(pub Option<&'b M::I>); pub fn go<'b, 's, M: It<I = &'s u8>>(_: Option<Sf<'b, M>>, x: &'s u8) -> &'b u8 { x } }
mod written_parameter { use super::*; pub struct Sf<'b, M: It>(pub PhantomData<Cell<(&'b u8, M::I)>>) where M::I: 'b; pub fn go<'b, 's>(_: Option<Sf<'b, (&'s u8,)>>, x: &'s u8) -> &'b u8 { x } }
mod written_value { use super::*; pub struct Sf<'b, M: It>(pub PhantomData<Cell<(&'b u8, M::I)>>) where M::I: 'b; pub fn go<'b, 's>(_: Sf<'b, (&'s u8,)>, x: &'s u8) -> &'b u8 { x } }
mod written_result { use super::*; pub struct Sf<'b, M: It>(pub PhantomData<Cell<(&'b u8, M::I)>>) where M::I: 'b; pub fn go<'b, 's>(x: &'s u8) -> (&'b u8, Option<Sf<'b, (&'s u8,)>>) { (x, None) } }
mod written_method { use super::*; pub struct Sf<'b, M: It>(pub PhantomData<Cell<(&'b u8, M::I)>>) where M::I: 'b; impl<'b, 's> Sf<'b, (&'s u8,)> { pub fn go(&self, x: &'s u8) -> &'b u8 { x } } }
mod written_inherent { use super::*; pub struct Sf<'b, M: It>(pub PhantomData<Cell<(&'b u8, M::I)>>) where M::I: 'b; impl<'b, 's> Sf<'b, (&'s u8,)> { pub fn go(x: &'s u8) -> &'b u8 { x } } }
mod written_inherent_option { use super::*; pub struct Sf<'b, M: It>(pub PhantomData<Cell<(&'b u8, M::I)>>) where M::I: 'b; impl<'b, 's> Sf<'b, (&'s u8,)> { pub fn go(_: Option<Self>, x: &'s u8) -> &'b u8 { x } } }
mod written_trait_self { use super::*; pub struct Sf<'b, M: It>(pub PhantomData<Cell<(&'b u8, M::I)>>) where M::I: 'b; impl<'b, 's> Tr for Sf<'b, (&'s u8,)> { type In = &'s u8; type Out = &'b u8; fn go(x: &'s u8) -> &'b u8 { x } } }
mod written_trait_option { use super::*; pub struct Sf<'b, M: It>(pub PhantomData<Cell<(&'b u8, M::I)>>) where M::I: 'b; impl<'b, 's> Tq<'b, 's> for Sf<'b, (&'s u8,)> { fn go(_: Option<Self>, x: &'s u8) -> &'b u8 { x } } }
mod written_generic { use super::*; pub struct Sf<'b, M: It>(pub PhantomData<Cell<(&'b u8, M::I)>>) where M::I: 'b; pub fn go<'b, 's, M: It<I = &'s u8>>(_: Option<Sf<'b, M>>, x: &'s u8) -> &'b u8 { x } }
mod compound_parameter { use super::*; pub struct Sf<'b, M>(pub PhantomData<Cell<(&'b u8, M)>>) where (M, u8): 'b; pub fn go<'b, 's>(_: Option<Sf<'b, &'s u8>>, x: &'s u8) -> &'b u8 { x } }
mod compound_value { use super::*; pub struct Sf<'b, M>(pub PhantomData<Cell<(&'b u8, M)>>) where (M, u8): 'b; pub fn go<'b, 's>(_: Sf<'b, &'s u8>, x: &'s u8) -> &'b u8 { x } }
mod compound_result { use super::*; pub struct Sf<'b, M>(pub PhantomData<Cell<(&'b u8, M)>>) where (M, u8): 'b; pub fn go<'b, 's>(x: &'s u8) -> (&'b u8, Option<Sf<'b, &'s u8>>) { (x, None) } }
mod compound_method { use super::*; pub struct Sf<'b, M>(pub PhantomData<Cell<(&'b u8, M)>>) where (M, u8): 'b; impl<'b, 's> Sf<'b, &'s u8> { pub fn go(&self, x: &'s u8) -> &'b u8 { x } } }
mod compound_inherent { use super::*; pub struct Sf<'b, M>(pub PhantomData<Cell<(&'b u8, M)>>) where (M, u8): 'b; impl<'b, 's> Sf<'b, &'s u8> { pub fn go(x: &'s u8) -> &'b u8 { x } } }
mod compound_inherent_option { use super::*; pub struct Sf<'b, M>(pub PhantomData<Cell<(&'b u8, M)>>) where (M, u8): 'b; impl<'b, 's> Sf<'b, &'s u8> { pub fn go(_: Option<Self>, x: &'s u8) -> &'b u8 { x } } }
mod compound_trait_self { use super::*; pub struct Sf<'b, M>(pub PhantomData<Cell<(&'b u8, M)>>) where (M, u8): 'b; impl<'b, 's> Tr for Sf<'b, &'s u8> { type In = &'s u8; type Out = &'b u8; fn go(x: &'s u8) -> &'b u8 { x } } }
mod compound_trait_option { use super::*; pub struct Sf<'b, M>(pub PhantomData<Cell<(&'b u8, M)>>) where (M, u8): 'b; impl<'b, 's> Tq<'b, 's> for Sf<'b, &'s u8> { fn go(_: Option<Self>, x: &'s u8) -> &'b u8 { x } } }
mod simple_parameter { use super::*; pub struct Sf<'b, M>(pub PhantomData<Cell<(&'b u8, M)>>) where M: 'b; pub fn go<'b, 's>(_: Option<Sf<'b, &'s u8>>, x: &'s u8) -> &'b u8 { x } }
mod simple_value { use super::*; pub struct Sf<'b, M>(pub PhantomData<Cell<(&'b u8, M)>>) where M: 'b; pub fn go<'b, 's>(_: Sf<'b, &'s u8>, x: &'s u8) -> &'b u8 { x } }
mod simple_result { use super::*; pub struct Sf<'b, M>(pub PhantomData<Cell<(&'b u8, M)>>) where M: 'b; pub fn go<'b, 's>(x: &'s u8) -> (&'b u8, Option<Sf<'b, &'s u8>>) { (x, None) } }
mod simple_method { use super::*; pub struct Sf<'b, M>(pub PhantomData<Cell<(&'b u8, M)>>) where M: 'b; impl<'b, 's> Sf<'b, &'s u8> { pub fn go(&self, x: &'s u8) -> &'b u8 { x } } }
mod simple_inherent { use super::*; pub struct Sf<'b, M>(pub PhantomData<Cell<(&'b u8, M)>>) where M: 'b; impl<'b, 's> Sf<'b, &'s u8> { pub fn go(x: &'s u8) -> &'b u8 { x } } }
mod simple_inherent_option { use super::*; pub struct Sf<'b, M>(pub PhantomData<Cell<(&'b u8, M)>>) where M: 'b; impl<'b, 's> Sf<'b, &'s u8> { pub fn go(_: Option<Self>, x: &'s u8) -> &'b u8 { x } } }
mod simple_trait_self { use super::*; pub struct Sf<'b, M>(pub PhantomData<Cell<(&'b u8, M)>>) where M: 'b; impl<'b, 's> Tr for Sf<'b, &'s u8> { type In = &'s u8; type Out = &'b u8; fn go(x: &'s u8) -> &'b u8 { x } } }
mod simple_trait_option { use super::*; pub struct Sf<'b, M>(pub PhantomData<Cell<(&'b u8, M)>>) where M: 'b; impl<'b, 's> Tq<'b, 's> for Sf<'b, &'s u8> { fn go(_: Option<Self>, x: &'s u8) -> &'b u8 { x } } }
