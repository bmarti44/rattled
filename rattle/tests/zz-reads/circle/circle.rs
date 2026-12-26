#![allow(unproved_code)]
// The circle goes through an `unsafe` trait's promise and a struct's inferred `Sync`. The user's code has no `unsafe`.
use lib::{Has, Shared, Tag};
mod lib {
    use std::cell::Cell;
    use std::marker::PhantomData;
    /// # Safety
    ///
    /// Several threads may use a `Shared<K>` at once.
    pub unsafe trait Vouches<K> {}
    pub struct Shared<K>(pub Cell<u8>, pub PhantomData<K>);
    pub trait Has: Sized { type C: Vouches<Self>; }
    // SAFETY: `K::C` vouches for it, and `Vouches` is an `unsafe` trait.
    unsafe impl<K: Has> Sync for Shared<K> {}
    /// # Safety
    ///
    /// The type has a public field of type `X`.
    pub unsafe trait Holds<X> {}
    pub struct Tag<T>(PhantomData<T>);
    // SAFETY: Threads may share a `T`, and so its public field, which is a `Shared<K>`.
    unsafe impl<K, T: Sync + Holds<Shared<K>>> Vouches<K> for Tag<T> {}
    #[macro_export]
    macro_rules! holder {
        ($name:ident, $of:ty) => {
            struct $name(pub $of);
            // SAFETY: That is its only field.
            unsafe impl $crate::lib::Holds<$of> for $name {}
        };
    }
}
struct Key;
holder!(Mine, Shared<Key>);
impl Has for Key { type C = Tag<Mine>; }
fn main() {
    let shared = Mine(Shared(std::cell::Cell::new(1), std::marker::PhantomData));
    std::thread::scope(|scope| { let it = &shared; scope.spawn(move || it.0.0.set(42)); });
    println!("{}", shared.0.0.get());
}
