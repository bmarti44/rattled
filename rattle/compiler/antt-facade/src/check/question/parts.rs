// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! What a project is made of, as bytes. Each type names all that it has once, for writing and for reading. So a new field or
//! form doesn't compile until somebody has decided about it.

use std::sync::Arc;
use std::sync::OnceLock;

use crate::check::question::bytes::AsBytes;
use crate::check::question::bytes::Reader;
use crate::check::question::bytes::Writer;
use crate::floors::Floor;
use crate::floors::TypedBy;
use crate::import_line;
use crate::import_line::Brings;
use crate::import_line::Line;
use crate::imports::Imports;
use crate::levels::Level;
use crate::levels::Levels;
use crate::levels::Parameter;
use crate::levels::Signature;
use crate::library::File;
use crate::library::Files;
use crate::library::Library;
use crate::library::Source;
use crate::module::Citation;
use crate::module::Definition;
use crate::module::Module;
use crate::module::Sum;
use crate::packed::Packed;
use crate::packed::Shared;
use crate::records::Records;
use crate::term::Fields;
use crate::term::Snippet;
use crate::term::Term;

macro_rules! structs {
    ($($type:ident { $($field:ident),* $(,)? })*) => {$(
        impl AsBytes for $type {
            fn write(&self, to: &mut Writer) {
                let $type { $($field),* } = self;
                $($field.write(to);)*
            }

            fn read(from: &mut Reader<'_>) -> Option<$type> {
                $(let $field = AsBytes::read(from)?;)*
                Some($type { $($field),* })
            }
        }
    )*};
}

macro_rules! lists {
    ($($type:ident),*) => {$(
        impl AsBytes for $type {
            fn write(&self, to: &mut Writer) {
                let $type(all) = self;
                all.write(to);
            }

            fn read(from: &mut Reader<'_>) -> Option<$type> {
                AsBytes::read(from).map($type)
            }
        }
    )*};
}

/// First the forms that have values, then the others.
macro_rules! enums {
    ($($type:ident { $($number:literal $form:ident ($($value:ident),+),)* ; $($other:literal $bare:ident,)* })*) => {$(
        impl AsBytes for $type {
            fn write(&self, to: &mut Writer) {
                match self {
                    $($type::$form($($value),+) => {
                        u8::write(&$number, to);
                        $($value.write(to);)+
                    })*
                    $($type::$bare => u8::write(&$other, to),)*
                }
            }

            fn read(from: &mut Reader<'_>) -> Option<$type> {
                Some(match u8::read(from)? {
                    $($number => {
                        $(let $value = AsBytes::read(from)?;)+
                        $type::$form($($value),+)
                    })*
                    $($other => $type::$bare,)*
                    _ => return None,
                })
            }
        }
    )*};
}

structs! {
    Module {
        path, has_level, instance, floor, has_no_line, below, direct, cited_floors, greater_number, authors, folders, small, signature,
        imports, opened, used, passed_on, passed_on_with_no_level, unfolded, withheld, authors_imports, definitions, has_wrong_parts,
        nodes, citations,
    }
    Definition {
        name, ty, body, opaque, location_id, signature, numbered, names_levels, numbers, cited, snippets, sum_of_terms,
    }
    Signature { further, least, is_optional, may_be_empty, has_no_level, has_no_instance }
    Parameter { name, key, least }
    Level { is_blank, constant, above_logic, above_further }
    Floor { keys, least, numbers, takes_no_level }
    TypedBy { written, generated, suffix }
    Snippet { text, column, location_id, level }
    Imports { written, served }
    Line { from, levels, terms, words, generics, brings }
}

lists!(Levels, Fields, Files, Records);

enums! {
    Term {
        0 Global(module, item),
        1 GlobalAt(module, item, levels),
        2 Local(number),
        3 Innermost(number),
        4 Variable(name),
        5 Number(number),
        6 Apply(function, argument),
        7 Lambda(name, body),
        8 Pi(name, domain, codomain),
        9 Let(name, value, body),
        10 LetInstance(value, body),
        11 RecordType(fields),
        12 Telescope(fields),
        13 Record(fields),
        14 Project(record, field),
        15 Pair(first, second),
        16 OrElse(first, second),
        17 Snippet(snippet),
        18 Tactic(name, fields),
        19 Cases(module, fields),
        20 Universe(level),
        21 UniverseAboveLevel(steps),
        22 UniverseAt(level),
        23 LevelNumber(level),
        24 InstancePi(name, domain, codomain),
        25 Opened(ty),
        26 Data(fields),
        27 Declared(fields),
        ;
        28 UniverseOfBody,
        29 OwnUniverse,
        30 UniverseAboveBothLevels,
        31 Missing,
    }
    Brings {
        0 Module(name),
        1 Items(items),
        ;
        2 Nothing,
    }
}

impl AsBytes for import_line::Level {
    fn write(&self, to: &mut Writer) {
        let import_line::Level { constant, above } = self;
        constant.write(to);
        above.write(to);
    }

    fn read(from: &mut Reader<'_>) -> Option<import_line::Level> {
        let (constant, above) = (AsBytes::read(from)?, AsBytes::read(from)?);
        Some(import_line::Level { constant, above })
    }
}

impl AsBytes for Box<Term> {
    fn write(&self, to: &mut Writer) {
        Term::write(self, to);
    }

    fn read(from: &mut Reader<'_>) -> Option<Box<Term>> {
        Term::read(from).map(Box::new)
    }
}

impl AsBytes for Arc<Imports> {
    fn write(&self, to: &mut Writer) {
        Imports::write(self, to);
    }

    fn read(from: &mut Reader<'_>) -> Option<Arc<Imports>> {
        Imports::read(from).map(Arc::new)
    }
}

/// The places in the term follow its nodes, in the narrowest type that has a number for each node.
impl AsBytes for Packed {
    fn write(&self, to: &mut Writer) {
        let (nodes, order) = self.nodes_and_order();
        nodes.len().write(to);
        nodes.iter().for_each(|it| it.write(to));

        order.len().write(to);
        let width = width_for(nodes.len());
        to.bytes.reserve(order.len() * width);
        order.iter().for_each(|it| to.bytes.extend_from_slice(&it.to_le_bytes()[..width]));
    }

    fn read(from: &mut Reader<'_>) -> Option<Packed> {
        let nodes = Vec::<Arc<Term>>::read(from)?;
        let (count, width) = (usize::read(from)?, width_for(nodes.len()));
        let bytes = from.take(count.checked_mul(width)?)?;
        let number = |it: &[u8]| it.iter().rev().fold(0, |all, byte| all << 8 | u32::from(*byte));
        let order = Vec::from_iter(bytes.chunks_exact(width).map(number));
        let has_all = order.iter().all(|it| (*it as usize) < nodes.len());
        has_all.then(|| Packed::new(nodes, &order))
    }
}

fn width_for(nodes: usize) -> usize {
    match nodes {
        ..=0x100 => 1,
        ..=0x1_0000 => 2,
        _ => 4,
    }
}

/// The new module makes its own when it is asked for some.
macro_rules! made_anew {
    ($($type:ty),*) => {$(
        impl AsBytes for $type {
            fn write(&self, _: &mut Writer) {}

            fn read(_: &mut Reader<'_>) -> Option<$type> {
                Some(<$type>::default())
            }
        }
    )*};
}

made_anew!(OnceLock<Sum>, Shared<Term>, Shared<Citation>);

/// A file's location id only places its errors.
impl AsBytes for File {
    fn write(&self, to: &mut Writer) {
        let File { text, location_id, is_lemma } = self;
        to.location_ids.push(*location_id);
        text.write(to);
        is_lemma.write(to);
    }

    fn read(from: &mut Reader<'_>) -> Option<File> {
        Some(File {
            location_id: from.location_ids.next()?,
            text: AsBytes::read(from)?,
            is_lemma: AsBytes::read(from)?,
        })
    }
}

/// The check itself sets the fields that aren't written. If one had a value before, the sums would differ.
impl AsBytes for Library {
    fn write(&self, to: &mut Writer) {
        let Library { name, source, roots: _, sum_of_roots: _, sees: _, identities: _ } = self;
        name.write(to);
        source.write(to);
    }

    fn read(from: &mut Reader<'_>) -> Option<Library> {
        let name = String::read(from)?;
        Some(Library::new(&name, AsBytes::read(from)?))
    }
}

impl AsBytes for Source {
    fn write(&self, to: &mut Writer) {
        match self {
            Source::Files(files) => {
                u8::write(&0, to);
                files.write(to);
            }
            Source::Module(module) => {
                u8::write(&1, to);
                module.write(to);
            }
            Source::Interface => u8::write(&2, to),
            // A check divides its modules only later. No bytes stand for this, so they can't be read.
            Source::Pieces(_) => u8::write(&3, to),
        }
    }

    fn read(from: &mut Reader<'_>) -> Option<Source> {
        match u8::read(from)? {
            0 => AsBytes::read(from).map(Source::Files),
            1 => AsBytes::read(from).map(Source::Module),
            2 => Some(Source::Interface),
            _ => None,
        }
    }
}
