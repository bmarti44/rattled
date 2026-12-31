// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Values as bytes, and back. Every number and length has a fixed size, with its lowest byte first.

use std::collections::BTreeMap;
use std::collections::BTreeSet;
use std::collections::HashMap;
use std::hash::Hash;
use std::sync::Arc;
use std::vec::IntoIter;

use antt_text::hash::Digest;

use crate::module::Citation;
use crate::project::Path;
use crate::term::Term;

pub(super) trait AsBytes: Sized {
    fn write(&self, to: &mut Writer);

    /// Nothing if the bytes aren't as [`AsBytes::write`] leaves them.
    fn read(from: &mut Reader<'_>) -> Option<Self>;
}

/// Paths, the nodes of terms and citations have numbers. Each is written out where it first comes, behind its number.
/// So a new project shares what the old one shared.
#[derive(Default)]
pub(super) struct Writer {
    pub(super) bytes: Vec<u8>,
    paths: HashMap<Path, u32>,
    nodes: HashMap<*const Term, u32>,
    citations: HashMap<*const Citation, u32>,
    /// Those of the files, in order. They are no part of the bytes.
    pub(super) location_ids: Vec<u32>,
}

pub(super) struct Reader<'a> {
    pub(super) rest: &'a [u8],
    paths: Vec<Path>,
    nodes: Vec<Arc<Term>>,
    citations: Vec<Arc<Citation>>,
    pub(super) location_ids: IntoIter<u32>,
}

impl<'a> Reader<'a> {
    pub(super) fn new(bytes: &'a [u8], location_ids: Vec<u32>) -> Reader<'a> {
        Reader {
            rest: bytes,
            paths: Vec::new(),
            nodes: Vec::new(),
            citations: Vec::new(),
            location_ids: location_ids.into_iter(),
        }
    }

    pub(super) fn take(&mut self, length: usize) -> Option<&'a [u8]> {
        self.rest.split_off(..length)
    }

    fn numbered<T: Clone>(
        &mut self,
        known: impl for<'r> Fn(&'r mut Reader<'a>) -> &'r mut Vec<T>,
        read: impl FnOnce(&mut Reader<'a>) -> Option<T>,
    ) -> Option<T> {
        let number = u32::read(self)? as usize;
        if number == known(self).len() {
            let new = read(self)?;
            known(self).push(new);
        }
        known(self).get(number).cloned()
    }
}

/// Writes its number, and returns whether that is a new one.
fn is_new<K: Eq + Hash>(key: K, known: &mut HashMap<K, u32>, bytes: &mut Vec<u8>) -> bool {
    let next = known.len() as u32;
    let number = *known.entry(key).or_insert(next);
    bytes.extend_from_slice(&number.to_le_bytes());
    number == next
}

impl AsBytes for Path {
    fn write(&self, to: &mut Writer) {
        if is_new(self.clone(), &mut to.paths, &mut to.bytes) {
            self.names().to_vec().write(to);
        }
    }

    fn read(from: &mut Reader<'_>) -> Option<Path> {
        from.numbered(|it| &mut it.paths, |it| Some(Path::new(Vec::read(it)?)))
    }
}

impl AsBytes for Arc<Term> {
    fn write(&self, to: &mut Writer) {
        if is_new(Arc::as_ptr(self), &mut to.nodes, &mut to.bytes) {
            Term::write(self, to);
        }
    }

    fn read(from: &mut Reader<'_>) -> Option<Arc<Term>> {
        from.numbered(|it| &mut it.nodes, |it| Term::read(it).map(Arc::new))
    }
}

impl AsBytes for Arc<Citation> {
    fn write(&self, to: &mut Writer) {
        if is_new(Arc::as_ptr(self), &mut to.citations, &mut to.bytes) {
            Citation::write(self, to);
        }
    }

    fn read(from: &mut Reader<'_>) -> Option<Arc<Citation>> {
        from.numbered(|it| &mut it.citations, |it| Citation::read(it).map(Arc::new))
    }
}

macro_rules! numbers {
    ($($type:ty),*) => {$(
        impl AsBytes for $type {
            fn write(&self, to: &mut Writer) {
                to.bytes.extend_from_slice(&self.to_le_bytes());
            }

            fn read(from: &mut Reader<'_>) -> Option<$type> {
                let bytes = from.take(size_of::<$type>())?;
                Some(<$type>::from_le_bytes(bytes.try_into().ok()?))
            }
        }
    )*};
}

numbers!(u8, u32, u64, u128);

impl AsBytes for usize {
    fn write(&self, to: &mut Writer) {
        (*self as u64).write(to);
    }

    fn read(from: &mut Reader<'_>) -> Option<usize> {
        u64::read(from)?.try_into().ok()
    }
}

impl AsBytes for bool {
    fn write(&self, to: &mut Writer) {
        u8::from(*self).write(to);
    }

    fn read(from: &mut Reader<'_>) -> Option<bool> {
        match u8::read(from)? {
            0 => Some(false),
            1 => Some(true),
            _ => None,
        }
    }
}

impl AsBytes for Digest {
    fn write(&self, to: &mut Writer) {
        to.bytes.extend_from_slice(&self.0);
    }

    fn read(from: &mut Reader<'_>) -> Option<Digest> {
        Some(Digest(from.take(32)?.try_into().ok()?))
    }
}

impl AsBytes for String {
    fn write(&self, to: &mut Writer) {
        self.len().write(to);
        to.bytes.extend_from_slice(self.as_bytes());
    }

    fn read(from: &mut Reader<'_>) -> Option<String> {
        let length = usize::read(from)?;
        Some(str::from_utf8(from.take(length)?).ok()?.to_string())
    }
}

impl<T: AsBytes> AsBytes for Option<T> {
    fn write(&self, to: &mut Writer) {
        self.is_some().write(to);
        self.iter().for_each(|it| it.write(to));
    }

    fn read(from: &mut Reader<'_>) -> Option<Option<T>> {
        match bool::read(from)? {
            true => T::read(from).map(Some),
            false => Some(None),
        }
    }
}

macro_rules! tuples {
    ($(($($type:ident $value:ident),*)),*) => {$(
        impl<$($type: AsBytes),*> AsBytes for ($($type,)*) {
            fn write(&self, to: &mut Writer) {
                let ($($value,)*) = self;
                $($value.write(to);)*
            }

            fn read(from: &mut Reader<'_>) -> Option<Self> {
                $(let $value = $type::read(from)?;)*
                Some(($($value,)*))
            }
        }
    )*};
}

tuples!((A a, B b), (A a, B b, C c));

macro_rules! lists {
    ($([$($param:tt)*] $type:ty, $item:ty;)*) => {$(
        impl<$($param)*> AsBytes for $type {
            fn write(&self, to: &mut Writer) {
                self.len().write(to);
                self.iter().for_each(|it| it.write(to));
            }

            fn read(from: &mut Reader<'_>) -> Option<$type> {
                (0..usize::read(from)?).map(|_| <$item>::read(from)).collect()
            }
        }
    )*};
}

lists! {
    [T: AsBytes] Vec<T>, T;
    [T: AsBytes] Box<[T]>, T;
    [T: AsBytes + Ord] BTreeSet<T>, T;
}

impl<K: AsBytes + Ord, V: AsBytes> AsBytes for BTreeMap<K, V> {
    fn write(&self, to: &mut Writer) {
        self.len().write(to);
        for (key, value) in self {
            key.write(to);
            value.write(to);
        }
    }

    fn read(from: &mut Reader<'_>) -> Option<BTreeMap<K, V>> {
        (0..usize::read(from)?).map(|_| Some((K::read(from)?, V::read(from)?))).collect()
    }
}
