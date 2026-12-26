#![allow(unproved_code)]
use std::marker::PhantomData;
use std::cell::Cell;
pub struct W<T: 'static>(pub PhantomData<Cell<T>>);
pub struct Kf<'s: 'static>(pub W<&'s u8>);
impl<'s> Kf<'s> {
    // SAFETY: `Kf<'s>` needs `'s: 'static`.
    pub fn ext(x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } }
}
fn f<'a>(x: &'a u8) -> &'static u8 { Kf::<'a>::ext(x) }
fn main() {
    let kept = { let it = Box::new(7u8); let kept = f(&it); println!("{}", kept); kept };
    let others: Vec<Box<u8>> = (0..64).map(|_| Box::new(99u8)).collect();
    println!("{} {}", kept, others.len());
}
