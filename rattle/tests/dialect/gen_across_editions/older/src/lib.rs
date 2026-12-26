// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A crate of 2021, where the name is `gen` or `r#gen`.

use std::ops::Deref;

pub struct Plain;

impl Plain {
    pub fn gen(&self) -> u8 {
        1
    }
}

/// Its own method comes before one of its target.
pub struct Around<T>(pub T);

impl<T> Around<T> {
    pub fn gen(&self) -> &'static str {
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
    fn gen(&self) -> u8;

    fn twice(&self) -> u8 {
        self.gen() * 2
    }
}

pub fn gen() -> u8 {
    3
}

pub fn from_raw() -> (u8, u8, u8) {
    raw::both()
}

/// Its first rule has the name.
#[macro_export]
macro_rules! kind_of {
    (gen $value:expr) => { $value + 1 };
    (r#gen $value:expr) => { $value + 2 };
    ($($other:tt)*) => { 0 };
}

/// What it writes is a macro of 2021 too.
#[macro_export]
macro_rules! define {
    ($name:ident) => {
        macro_rules! $name {
            (gen) => { "gen" };
            ($other:tt) => { "other" };
        }
    };
}

#[macro_export]
macro_rules! call {
    ($value:expr) => { $value.gen() };
}

mod raw;
