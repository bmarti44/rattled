// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! The library reads a `dyn` of its own traits as if the impl behind it gave no ghost member, and then no method
//! promises anything. This crate's theorem shows that any impl fits there, whatever it does promise, since each function
//! here takes any. So whoever makes such a `dyn` without a proof needs no `unsafe`, nor for one of a trait that has `Clone`
//! or `Hasher` below it. With `borrowed.rt`, they cover each `dyn` that the library's code calls, but for those of two traits:
//! nobody else can impl `Any`, and the methods of `AnyArguments`, behind `fmt::Arguments`, have no contract. The types are `'static`,
//! since no proof can be generated yet for some of the others. No contract speaks of that.

use std::error::Error;
use std::fmt::{self, Debug, Display};
use std::future::Future;
use std::hash::Hasher;
use std::io::{self, BufRead, Read, Seek};
use std::panic::{self, PanicHookInfo};
use std::task::{Task, Waker};

macro_rules! hides {
    ($($name:ident [$($bound:tt)*])*) => {$(
        pub fn $name<A: 'static, B: 'static, T: $($bound)* + 'static>(it: Box<T>) -> Box<dyn $($bound)*> {
            it
        }
    )*};
}

hides! {
    display [Display]
    debug [Debug]
    text_writer [fmt::Write]
    error [Error]
    reader [Read]
    buffered_reader [BufRead]
    writer [io::Write]
    seeker [Seek]
    iterator [Iterator<Item = A>]
    double_ended_iterator [DoubleEndedIterator<Item = A>]
    exact_size_iterator [ExactSizeIterator<Item = A>]
    future [Future<Output = A>]
    hasher [Hasher]
    function [Fn(A) -> B]
    changing_function [FnMut(A) -> B]
    function_once [FnOnce(A) -> B]
    view [AsRef<A>]
    text_view [AsRef<str>]
    slice_view [AsRef<[A]>]
}

pub fn task<T: Task + Send + Sync + 'static>(it: T) -> Waker {
    Waker::new(it)
}

pub fn hook<F: Fn(&PanicHookInfo<'_>) + Send + Sync + 'static>(it: F) {
    panic::set_hook(Box::new(it));
}
