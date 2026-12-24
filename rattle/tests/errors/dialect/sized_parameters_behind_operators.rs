// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! An impl that needs a size doesn't cover a `?Sized` parameter where a `*`, a `[]`, an `.await` or a method
//! call finds it, though the program doesn't name it.

use std::future::Future;
use std::marker::PhantomData;
use std::mem::needs_drop;
use std::ops::{Deref, Index, IndexMut};
use std::pin::Pin;
use std::task::{Context, Poll};

struct Tag<T: ?Sized>(PhantomData<T>);

impl<T> Deref for Tag<T> {
    type Target = bool;

    fn deref(&self) -> &bool {
        if needs_drop::<T>() { &true } else { &false }
    }
}

impl<T> Future for Tag<T> {
    type Output = bool;

    fn poll(self: Pin<&mut Self>, _context: &mut Context<'_>) -> Poll<bool> {
        Poll::Ready(needs_drop::<T>())
    }
}

struct Text<T: ?Sized>(PhantomData<T>);

impl<T> Deref for Text<T> {
    type Target = str;

    fn deref(&self) -> &str {
        if needs_drop::<T>() { "drops" } else { "" }
    }
}

struct Table([bool; 2]);

impl<T> Index<PhantomData<T>> for Table {
    type Output = bool;

    fn index(&self, _index: PhantomData<T>) -> &bool {
        &self.0[needs_drop::<T>() as usize]
    }
}

impl<T> IndexMut<PhantomData<T>> for Table {
    fn index_mut(&mut self, _index: PhantomData<T>) -> &mut bool {
        &mut self.0[needs_drop::<T>() as usize]
    }
}

struct Open<T: ?Sized>(u8, PhantomData<T>);

impl<T: ?Sized> Deref for Open<T> {
    type Target = u8;

    fn deref(&self) -> &u8 {
        &self.0
    }
}

impl<T: ?Sized> Index<PhantomData<T>> for Open<T> {
    type Output = u8;

    fn index(&self, _index: PhantomData<T>) -> &u8 {
        &self.0
    }
}

trait Tells {
    fn by_star(&self) -> bool;
    fn by_method(&self) -> bool;
    fn by_text(&self) -> usize;
    fn by_index(&self) -> bool;
    fn by_write(&self, table: &mut Table);
    fn by_await(&self);
    fn fine(&self) -> u8;
}

impl<P: ?Sized> Tells for P {
    fn by_star(&self) -> bool {
        let tag = Tag::<P>(PhantomData);
        *tag
    }

    fn by_method(&self) -> bool {
        let tag = Tag::<P>(PhantomData);
        tag.then_some(1).is_some()
    }

    fn by_text(&self) -> usize {
        let text = Text::<P>(PhantomData);
        text.len()
    }

    fn by_index(&self) -> bool {
        Table([false, true])[PhantomData::<P>]
    }

    fn by_write(&self, table: &mut Table) {
        table[PhantomData::<P>] = true;
    }

    fn by_await(&self) {
        let _later = async { Tag::<P>(PhantomData).await };
    }

    fn fine(&self) -> u8 {
        let (open, tag) = (Open::<P>(1, PhantomData), Tag::<&P>(PhantomData));
        *open + open.count_ones() as u8 + open[PhantomData] + *tag as u8
    }
}

fn main() {
    let words = [String::new()];
    println!("{} {}", words[..].by_star(), words[..].fine());
}
