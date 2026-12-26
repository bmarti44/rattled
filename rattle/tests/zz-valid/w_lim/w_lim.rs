#![allow(unproved_code)]
// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
use std::marker::PhantomData;
pub trait It { type I; }
impl<A> It for (A,) { type I = A; }
pub struct R<'b, M: It>(pub PhantomData<&'b M::I>);
pub trait Plain { fn has(&self) -> usize; }
impl<'x, 'y> Plain for R<'y, (&'x u8,)> { fn has(&self) -> usize { 1 } }
pub trait Ty<Z> { fn has(&self) -> usize; }
impl<'x, 'y> Ty<&'x u8> for R<'y, (&'x u8,)> { fn has(&self) -> usize { 1 } }
pub trait Lt<'x> { fn has(&self) -> usize; }
impl<'x, 'y> Lt<'x> for R<'y, (&'x u8,)> { fn has(&self) -> usize { 1 } }
pub trait Gen<'y> { fn has(&self) -> usize; }
impl<'y, M: It> Gen<'y> for R<'y, M> { fn has(&self) -> usize { 1 } }
pub struct Around<'x, 'y>(pub R<'y, (&'x u8,)>);
impl<'x, 'y> Lt<'x> for Around<'x, 'y> { fn has(&self) -> usize { 2 } }
pub fn passes<'x>(it: &impl Lt<'x>) -> usize { it.has() }
pub fn e01_plain<'a: 'b, 'b>(r: R<'b, (&'a u8,)>) -> usize { let x: &dyn Plain = &r; x.has() }
pub fn e02_type<'a: 'b, 'b>(r: R<'b, (&'a u8,)>) -> usize { let x: &dyn Ty<&'a u8> = &r; x.has() }
pub fn e03_lifetime<'a: 'b, 'b>(r: R<'b, (&'a u8,)>) -> usize { let x: &dyn Lt<'a> = &r; x.has() }
pub fn e04_generic_impl<'a: 'b, 'b>(r: R<'b, (&'a u8,)>) -> usize { let x: &dyn Gen<'b> = &r; x.has() }
pub fn e05_around<'a: 'b, 'b>(r: R<'b, (&'a u8,)>) -> usize { let r = Around(r); let x: &dyn Lt<'a> = &r; x.has() }
pub fn e06_passed<'a: 'b, 'b>(r: R<'b, (&'a u8,)>) -> usize { passes(&r) }
pub fn e07_box<'a: 'b, 'b>(r: R<'b, (&'a u8,)>) -> Box<dyn Plain + 'b> { Box::new(r) }
#[derive(Clone)]
pub struct D1<'b, M: It>(pub PhantomData<&'b M::I>);
#[derive(Copy)]
pub struct D2<'b, M: It>(pub PhantomData<&'b M::I>);
impl<'b, M: It> Clone for D2<'b, M> { fn clone(&self) -> Self { *self } }
#[derive(Clone, Debug, PartialEq, Eq, Hash, PartialOrd, Ord, Default)]
pub struct D3<'b, M: It>(pub PhantomData<&'b M::I>);
#[derive(Clone, Copy)]
pub struct D4<'b, M: It>(pub PhantomData<&'b M::I>) where M::I: 'b;
#[derive(Clone, Copy)]
pub struct D5<'b, M: 'b>(pub PhantomData<&'b M>);
#[derive(Clone, Copy)]
pub struct D6<'b, M>(pub PhantomData<&'b M>);
