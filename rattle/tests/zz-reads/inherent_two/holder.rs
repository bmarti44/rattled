#![allow(unproved_code)]
use std::marker::PhantomData;
use std::cell::Cell;
pub struct W<T: 'static>(pub PhantomData<Cell<T>>);
pub struct Kf<'s: 'static>(pub W<&'s u8>);
impl<'s> Kf<'s> {
    // SAFETY: `Kf<'s>` needs `'s: 'static`.
    pub fn ext(x: &'s u8) -> &'static u8 { unsafe { &*(x as *const u8) } }
}
