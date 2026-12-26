#![allow(unproved_code)]
#![allow(dead_code)]
use std::marker::PhantomData; use std::cell::Cell;
pub struct W<'a, 'b: 'a>(pub PhantomData<Cell<(&'a u8, &'b u8)>>); pub trait Tr { type In; type Out; fn go(x: Self::In) -> Self::Out; } pub trait Ta { type In; type Out; } impl<'a, 'b> Ta for W<'a, 'b> { type In = &'b u8; type Out = &'a u8; } pub trait Sub: Ta { fn go(x: Self::In) -> Self::Out; } impl<'a, 'b> Sub for W<'a, 'b> { fn go(x: &'b u8) -> &'a u8 { x } } fn g<T: Sub>(x: T::In) -> T::Out { T::go(x) } 
fn f<'a>(x: &'a u8) -> &'static u8 { g::<W<'_, '_>>(x) }
fn main() {
    let kept = { let it = Box::new(7u8); let kept = f(&it); println!("{}", kept); kept };
    let others: Vec<Box<u8>> = (0..64).map(|_| Box::new(99u8)).collect();
    println!("{} {}", kept, others.len());
}
