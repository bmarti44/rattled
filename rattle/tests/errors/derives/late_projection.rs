// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! In Rust, this `Clone` asks for `T::Of<Key>: Clone`. That `Key` owns a `Key` follows from a derived impl
//! too, so it can't be said yet.

use std::rc::Rc;

trait Keyed {
    type Of<X>;
}

#[derive(Clone)]
struct Key;

type Owned<X> = <X as ToOwned>::Owned;

#[derive(Clone)]
struct Map<T: Keyed>(Rc<T::Of<Owned<Key>>>);

#[derive(Clone)]
struct Plain<T: Keyed>(Rc<T::Of<Key>>);

struct Written<T: Keyed>(Rc<T::Of<Owned<Key>>>);

impl<T: Keyed> Clone for Written<T>
where
    T::Of<Owned<Key>>: Clone,
{
    fn clone(&self) -> Self {
        Written(self.0.clone())
    }
}
