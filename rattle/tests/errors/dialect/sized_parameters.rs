// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A `?Sized` parameter can't be passed on for one that has a size. `needs_drop` and others would answer for
//! the reference that stands in for text or a slice.

use std::marker::PhantomData;
use std::mem::needs_drop;

fn drops<T>(_value: &T) -> bool {
    needs_drop::<T>()
}

struct Kind<T>(PhantomData<T>);

impl<T> Kind<T> {
    const DROPS: bool = false;

    fn of(_value: &T) -> Self {
        Kind(PhantomData)
    }

    fn drops(&self) -> bool {
        needs_drop::<T>()
    }
}

trait Asks {
    fn asks() -> bool;
}

impl<T> Asks for Kind<T> {
    fn asks() -> bool {
        needs_drop::<T>()
    }
}

struct Open<T: ?Sized>(PhantomData<T>);

impl<T> Asks for Open<T> {
    fn asks() -> bool {
        needs_drop::<T>()
    }
}

fn says<K: Asks>(_kind: &K) -> bool {
    K::asks()
}

trait Shows<T> {}

trait Own {
    fn sized(&self) -> bool
    where
        Self: Sized,
    {
        needs_drop::<Self>()
    }
}

impl<P: ?Sized> Own for P {}

trait Tells {
    fn by_function(&self) -> bool;
    fn by_struct(&self) -> bool;
    fn by_name(&self) -> bool;
    fn by_type(&self) -> bool;
    fn by_impl(&self) -> bool;
    fn by_argument(&self) -> bool;
    fn by_dyn(&self) -> bool;
    fn by_clause(&self) -> bool;
}

impl<P: ?Sized> Tells for P {
    fn by_function(&self) -> bool {
        drops(self)
    }

    fn by_struct(&self) -> bool {
        Kind::of(self).drops()
    }

    fn by_name(&self) -> bool {
        let ask: fn(&P) -> bool = drops::<P>;
        ask(self)
    }

    fn by_type(&self) -> bool {
        <Kind<P> as Asks>::asks()
    }

    fn by_impl(&self) -> bool {
        <Open<P> as Asks>::asks()
    }

    fn by_argument(&self) -> bool {
        says(&Open::<P>(PhantomData))
    }

    fn by_dyn(&self) -> bool {
        let shown: Option<&dyn Shows<P>> = None;
        shown.is_some()
    }

    fn by_clause(&self) -> bool {
        self.sized()
    }
}

fn main() {
    let words = [String::new()];
    println!("{} {} {}", words[..].by_function(), words[..].by_struct(), words[..].by_name());
    println!("{} {} {} {}", words[..].by_type(), words[..].by_impl(), words[..].by_argument(), words[..].by_clause());
}
