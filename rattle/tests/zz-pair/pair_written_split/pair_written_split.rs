#![allow(unproved_code)]
#![allow(dead_code)]
use std::marker::PhantomData; use std::cell::Cell;
pub struct W<'a, 'b: 'a>(pub PhantomData<Cell<(&'a u8, &'b u8)>>); pub trait Tr { type In; type Out; fn go(x: Self::In) -> Self::Out; } pub trait Ta { type In; type Out; } impl<'a, 'b> Ta for W<'a, 'b> { type In = &'b u8; type Out = &'a u8; } pub trait Q { fn go(x: <Self as Ta>::In) -> <Self as Ta>::Out where Self: Ta; } impl<'a, 'b> Q for W<'a, 'b> { fn go(x: &'b u8) -> &'a u8 { x } } 
fn f<'a>(x: &'a u8) -> &'static u8 { <W<'_, '_> as Q>::go(x) }
fn main() {
    let kept = { let it = Box::new(7u8); let kept = f(&it); println!("{}", kept); kept };
    let others: Vec<Box<u8>> = (0..64).map(|_| Box::new(99u8)).collect();
    println!("{} {}", kept, others.len());
}
