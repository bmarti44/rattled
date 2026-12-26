// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A crate of 2024, where the name is `r#gen`.

use std::ops::Deref;

pub struct Plain;

impl Plain {
    pub fn r#gen(&self) -> u8 {
        1
    }
}

/// Its own method comes before one of its target.
pub struct Around<T>(pub T);

impl<T> Around<T> {
    pub fn r#gen(&self) -> &'static str {
        "outer"
    }
}

impl<T> Deref for Around<T> {
    type Target = T;

    fn deref(&self) -> &T {
        &self.0
    }
}

pub trait Source {
    fn r#gen(&self) -> u8;

    fn twice(&self) -> u8 {
        self.r#gen() * 2
    }
}

pub fn r#gen() -> u8 {
    3
}

/// Its first rule has the keyword.
#[macro_export]
macro_rules! kind_of {
    (gen $value:expr) => { $value + 1 };
    (r#gen $value:expr) => { $value + 2 };
    ($($other:tt)*) => { 0 };
}

#[macro_export]
macro_rules! call {
    ($value:expr) => { $value.r#gen() };
}
