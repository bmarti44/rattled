// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Some traits' contracts are kept by every impl that gives no ghost member, whatever it does. So a build without
//! proofs lets anyone write one. The theorem of this crate shows that, since its impls do what their closures do, of
//! which nothing is known. `compiler/resolve/tests/allowed` checks that each method is here that `KEPT_BY_ALL` in
//! `compiler/resolve` says it of.

pub mod borrowed;
pub mod hidden;
pub mod polled;

use std::fmt::{self, Binary, Display, Formatter, LowerExp, LowerHex, Octal, UpperExp, UpperHex, Write};
use std::hash::Hasher;
use std::marker::PhantomData;

pub struct Any<T, F> {
    pub make: F,
    pub result: PhantomData<T>,
}

impl<T, F: FnMut() -> Option<T>> Iterator for Any<T, F> {
    type Item = T;

    fn next(&mut self) -> Option<T> {
        (self.make)()
    }

    fn nth(&mut self, _index: usize) -> Option<T> {
        (self.make)()
    }

    fn last(mut self) -> Option<T> {
        (self.make)()
    }
}

impl<T, F: FnMut() -> Option<T>> DoubleEndedIterator for Any<T, F> {
    fn next_back(&mut self) -> Option<T> {
        (self.make)()
    }

    fn nth_back(&mut self, _index: usize) -> Option<T> {
        (self.make)()
    }
}

macro_rules! shows {
    ($($name:ident)*) => {$(
        impl<T, F: Fn(&mut Formatter<'_>) -> fmt::Result> $name for Any<T, F> {
            fn fmt(&self, f: &mut Formatter<'_>) -> fmt::Result {
                (self.make)(f)
            }
        }
    )*};
}

shows!(Binary LowerExp LowerHex Octal UpperExp UpperHex);

/// A closure takes one type of formatter. So where the type may be any, others say what to write and what to answer.
pub struct Shown<F, G, H> {
    pub fmt: F,
    pub next: G,
    pub answer: H,
}

impl<F, G, H> Display for Shown<F, G, H>
where
    F: Fn(&mut Formatter<'_>) -> fmt::Result,
    G: Fn() -> Option<String>,
    H: Fn() -> fmt::Result,
{
    fn fmt(&self, f: &mut Formatter<'_>) -> fmt::Result {
        (self.fmt)(f)
    }

    fn fmt_to<W: Write>(&self, f: &mut Formatter<'_, W>) -> fmt::Result {
        while let Some(text) = (self.next)() {
            let _ = f.write_str(&text);
        }
        (self.answer)()
    }
}

/// It may lend its text.
pub struct Writer<F, G> {
    pub write: F,
    pub lends: G,
    pub text: String,
}

impl<F: FnMut(&str) -> fmt::Result, G: Fn() -> bool> Write for Writer<F, G> {
    fn write_str(&mut self, text: &str) -> fmt::Result {
        (self.write)(text)
    }

    fn string_for_fmt(&mut self) -> Option<&mut String> {
        if (self.lends)() { Some(&mut self.text) } else { None }
    }
}

macro_rules! writes {
    ($($name:ident $number:ty)*) => {$(
        fn $name(&mut self, _number: $number) {
            (self.write)();
        }
    )*};
}

impl<F: FnMut(), G: Fn() -> u64> Hasher for Writer<F, G> {
    fn finish(&self) -> u64 {
        (self.lends)()
    }

    fn write(&mut self, _bytes: &[u8]) {
        (self.write)();
    }

    writes! {
        write_u8 u8 write_u16 u16 write_u32 u32 write_u64 u64 write_u128 u128 write_usize usize
        write_i8 i8 write_i16 i16 write_i32 i32 write_i64 i64 write_i128 i128 write_isize isize
    }
}
