// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A sum over all of a project that a yes can hang on. It is made from the project itself and knows nothing of the bytes. So if
//! those leave something out, the project that is built from them has another sum.

use std::fmt;
use std::hash::Hash;
use std::hash::Hasher;

use antt_elab::session::RestedOn;
use antt_text::hash::Digest;
use antt_text::hash::Sha256;

use crate::check::Leaves;
use crate::check::hashed::Hashed;
use crate::library::File;
use crate::library::Files;
use crate::library::Library;
use crate::library::Source;
use crate::module::Definition;
use crate::module::Module;
use crate::packed::Packed;
use crate::project::Project;

/// One for each field of the project, under its name.
#[derive(Clone, PartialEq)]
pub(super) struct Sums(Vec<(&'static str, Digest)>);

impl Sums {
    /// `lists` has the sum of each cache's list. A project that is yet to be asked by them doesn't hold them.
    ///
    /// No struct in here is taken apart with `..`, so a new field doesn't compile until somebody has decided about it.
    pub(super) fn of(project: &Project, lists: &[Option<Digest>]) -> Sums {
        let Project {
            // Their paths are places, and their files are named by `hashed`.
            folders,
            hashed,
            whole,
            axioms,
            // Paths again, and `lists` stands for their files.
            caches: _,
            interfaces,
            // Threads.
            looking_for_damage: _,
            shared,
            passed_on,
            records,
            libraries,
            exports,
            held_back,
            reported_alone,
            indirect,
            computed,
            described,
            // They place an error.
            handles: _,
            redirects,
            floors,
            homes,
            stand_in_tables,
            typed_by,
            greater_number,
            has_few_mounts,
            leaves_no_files,
            problems,
        } = project;
        let Hashed { libraries: texts, caches: _, changed: _ } = hashed;
        // Only a check that leaves nothing reads them. Any other hands them on.
        let linked_by = matches!(Leaves::of(project), Leaves::Nothing).then_some(records);

        Sums(vec![
            ("folders", sum(&Vec::from_iter(folders.iter().map(|it| &it.0)))),
            ("texts", sum(texts)),
            ("whole", sum(whole)),
            ("axioms", sum(&Vec::from_iter(axioms.iter().map(|(RestedOn { module, name }, it)| (module, name, it))))),
            ("caches", sum(&lists)),
            ("interfaces", sum(&Vec::from_iter(interfaces.iter().map(|(it, is_passed_on)| (it.stated_hash(), is_passed_on))))),
            ("shared", sum(shared)),
            ("passed_on", sum(passed_on)),
            ("records", sum(&linked_by)),
            ("libraries", sum_by(|to| each(libraries, to, library))),
            ("exports", sum(exports)),
            ("held_back", sum(held_back)),
            ("reported_alone", sum(reported_alone)),
            ("indirect", sum(indirect)),
            ("computed", sum(computed)),
            ("described", sum(described)),
            ("redirects", sum(redirects)),
            ("floors", sum(&floors.encode())),
            ("homes", sum(&homes.0)),
            ("stand_in_tables", sum(stand_in_tables)),
            ("typed_by", sum(typed_by)),
            ("greater_number", sum(greater_number)),
            ("has_few_mounts", sum(has_few_mounts)),
            ("leaves_no_files", sum(leaves_no_files)),
            ("problems", sum(problems)),
        ])
    }

    /// The first field in which they differ.
    pub(super) fn difference(&self, other: &Sums) -> Option<&'static str> {
        let mut both = self.0.iter().zip(&other.0);
        both.find_map(|(one, other)| (one != other).then_some(one.0))
    }

    /// Of them all.
    pub(super) fn whole(&self) -> Digest {
        self.but(&[])
    }

    /// Of all but these fields.
    pub(super) fn but(&self, names: &[&str]) -> Digest {
        sum(&Vec::from_iter(self.0.iter().filter(|it| !names.contains(&it.0))))
    }
}

/// For a mark, which only has to show where two questions differ.
impl fmt::Display for Sums {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("sums")?;
        self.0.iter().try_for_each(|(name, sum)| write!(f, " {name}={}", start_of(*sum)))
    }
}

/// Enough to tell two values apart that nobody made to agree.
pub(super) fn start_of(sum: Digest) -> String {
    sum.to_hex()[..16].to_string()
}

pub(super) fn sum(value: &impl Hash) -> Digest {
    sum_by(|to| value.hash(to))
}

fn sum_by(write: impl FnOnce(&mut Summing)) -> Digest {
    let mut all = Summing::default();
    write(&mut all);
    all.finish_whole()
}

fn each<T>(all: &[T], to: &mut Summing, add: impl Fn(&T, &mut Summing)) {
    all.len().hash(to);
    all.iter().for_each(|it| add(it, to));
}

fn library(library: &Library, to: &mut Summing) {
    // The last has what antt has asked for, which is nothing yet.
    let Library { name, source, roots, sum_of_roots, sees, identities: _ } = library;
    (name, roots, sum_of_roots, sees).hash(to);
    std::mem::discriminant(source).hash(to);
    match source {
        Source::Files(Files(all)) => {
            all.len().hash(to);
            for (suffix, files) in all {
                suffix.hash(to);
                each(files, to, file);
            }
        }
        Source::Module(it) => module(it, to),
        // A question has none of the first.
        Source::Pieces(_) | Source::Interface => {}
    }
}

fn file(file: &File, to: &mut Summing) {
    // The location id places an error.
    let File { text, location_id: _, is_lemma } = file;
    (text, is_lemma).hash(to);
}

fn module(module: &Module, to: &mut Summing) {
    let Module {
        path,
        has_level,
        instance,
        floor,
        has_no_line,
        below,
        direct,
        cited_floors,
        greater_number,
        authors,
        folders,
        small,
        signature,
        imports,
        opened,
        used,
        passed_on,
        passed_on_with_no_level,
        unfolded,
        withheld,
        authors_imports,
        definitions,
        has_wrong_parts,
        // What the definitions have, once each.
        nodes: _,
        citations: _,
    } = module;
    (path, has_level, instance, floor, has_no_line, below, direct, cited_floors, greater_number).hash(to);
    (authors, folders, small, signature, imports, opened, used, passed_on, passed_on_with_no_level).hash(to);
    (unfolded, withheld, authors_imports, has_wrong_parts).hash(to);
    each(definitions, to, definition);
}

fn definition(definition: &Definition, to: &mut Summing) {
    let Definition {
        name,
        ty,
        body,
        opaque,
        location_id,
        signature,
        numbered,
        names_levels,
        numbers,
        cited,
        snippets,
        // It may have been made long ago, so it doesn't count here.
        sum_of_terms: _,
    } = definition;
    (name, opaque, location_id, signature, numbered, names_levels, numbers, cited, snippets).hash(to);
    term(ty, to);
    term(body, to);
}

fn term(term: &Packed, to: &mut Summing) {
    term.hash_unplaced(to);
    Vec::from_iter(term.snippet_ids()).hash(to);
}

/// Hashes many small values faster than one by one.
#[derive(Default)]
struct Summing {
    waiting: Vec<u8>,
    sum: Sha256,
}

const MOST_WAITING: usize = 1 << 16;

impl Summing {
    fn finish_whole(mut self) -> Digest {
        self.sum.update(&self.waiting);
        self.sum.finish()
    }
}

impl Hasher for Summing {
    fn write(&mut self, bytes: &[u8]) {
        if self.waiting.len() + bytes.len() > MOST_WAITING {
            self.sum.update(&self.waiting);
            self.waiting.clear();
        }
        match bytes.len() > MOST_WAITING {
            true => self.sum.update(bytes),
            false => self.waiting.extend_from_slice(bytes),
        }
    }

    /// Nobody asks for so few bits.
    fn finish(&self) -> u64 {
        let mut all = self.sum.clone();
        all.update(&self.waiting);
        all.finish().0.into_iter().take(8).fold(0, |bits, byte| bits << 8 | u64::from(byte))
    }
}
