#![allow(unproved_code)]
#![allow(dead_code)]
use std::marker::PhantomData;
pub trait It { type I; }
pub trait View<'a> { type Out; }
pub struct Cl<'a>(pub &'a u8);
impl<'a> It for Cl<'a> { type I = &'a u8; }
impl<'a> View<'a> for Cl<'a> { type Out = &'a u8; }
// No own bound but on a parameter, as `List` in our compiler has.
pub struct Plain<'a, T>(pub PhantomData<(&'a u8, &'a T)>);
impl<'a, T: View<'a>> Plain<'a, T> { pub fn len(self) -> usize { 0 } }
pub fn plain(x: Plain<'_, Cl<'_>>) -> usize { x.len() }
// Its own bound is on an associated type, and the method ties two lifetimes that the caller has apart.
pub struct Tied<'a, T: It>(pub PhantomData<(&'a u8, T)>) where T::I: 'a;
impl<'a, T: It> Tied<'a, T> where T::I: 'a { pub fn free(self) -> usize { 0 } }
impl<'a, T: It + View<'a>> Tied<'a, T> where T::I: 'a { pub fn len(self) -> usize { 0 } }
pub fn tied_one<'a>(x: Tied<'a, Cl<'a>>) -> usize { x.len() }
pub fn free_two(x: Tied<'_, Cl<'_>>) -> usize { x.free() }
pub fn tied_two(x: Tied<'_, Cl<'_>>) -> usize { x.len() }
