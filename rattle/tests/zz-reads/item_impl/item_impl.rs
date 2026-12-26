#![allow(unproved_code)]
use std::marker::PhantomData;
use std::cell::Cell;
pub trait It { type I; }
impl<A> It for (A,) { type I = A; }
pub struct Pi<M: It>(pub PhantomData<Cell<M::I>>) where M::I: 'static;
pub struct Pb<'b, M: It>(pub PhantomData<Cell<(M::I, &'b u8)>>) where M::I: 'b;
pub fn by_parameter<'s>(_: Option<Pi<(&'s u8,)>>, x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } }
pub fn by_shorter<'b, 's>(_: Option<Pb<'b, (&'s u8,)>>, _: &'b u8, x: &'s u8) -> &'b u8 { unsafe { &*(x as *const u8) } }
impl<'s> Pi<(&'s u8,)> { pub fn by_impl(x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } } }
fn f<'a>(x: &'a u8) -> &'static u8 { <Pi<(&'a u8,)>>::by_impl(x) }
fn main() {
    let kept = { let it = Box::new(7u8); let kept = f(&it); println!("{}", kept); kept };
    let others: Vec<Box<u8>> = (0..64).map(|_| Box::new(99u8)).collect();
    println!("{} {}", kept, others.len());
}
