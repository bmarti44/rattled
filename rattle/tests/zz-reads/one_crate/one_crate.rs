#![allow(unproved_code)]
use std::marker::PhantomData;
use std::cell::Cell;
pub struct W<T: 'static>(pub PhantomData<Cell<T>>);
pub struct Kf<'s>(pub W<&'s u8>);
/// # Safety
///
/// `'s` is `'static`.
pub unsafe trait IsStatic<'s> {}
// SAFETY: `W<&'s u8>` needs `'s: 'static`.
unsafe impl<'s> IsStatic<'s> for Kf<'s> {}
pub fn ext<'s, T: IsStatic<'s>>(_: Option<T>, x: &'s u8) -> &'static u8 {
    // SAFETY: `T` shows that `'s` is `'static`.
    unsafe { &*(x as *const u8) }
}
fn f<'a>(x: &'a u8) -> &'static u8 { ext(None::<Kf<'a>>, x) }
fn main() {
    let kept = { let it = Box::new(7u8); let kept = f(&it); println!("{}", kept); kept };
    let others: Vec<Box<u8>> = (0..64).map(|_| Box::new(99u8)).collect();
    println!("{} {}", kept, others.len());
}
