// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Feed a single question straight into SHA-256. Each write has a length, each collection a count,
//! and variants a tag. Only compare within one image, target and format. Never use a fingerprint
//! computed for interning, in particular Definition::hash, for the terms themselves.
//!
//! Omissions, all here. The enclosing structs are destructured without '..'.
//! * Handles and File.location_id only place errors. Only successes travel.
//! * Keep original path bytes, even components Rust Path equality ignores. Only the sandbox mount
//!   behind a root link can move. Inputs are immutable for the whole action.
//!   An interface is represented by its verified header and body digest, not its storage or offsets.
//! * Project.looking_for_damage and Hashed.changed are checked before taking a result.
//! * Listed.starts, Module.nodes and citations, and Definition.sum_of_terms are derived indices or
//!   memoized sums. Encode the original lines, complete packed terms, snippets and citations.
//! * No name with problems, permitted axioms, a prefilled Library.identities, a Source::Pieces,
//!   an unheld library, an unknown build or an AnTT override. Always ask in those cases.

use std::collections::BTreeMap;
use std::fs;
use std::hash::{Hash, Hasher};
use std::io;
use std::os::unix::fs::PermissionsExt;
use std::path::{Path, PathBuf};

use antt_elab::artifact::{build_is_identified, kernel_id};
use antt_text::hash::Sha256;

use super::Project;
use crate::check::hashed::Hashed;
use crate::library::{File, Files, Library, Source};
use crate::module::{Definition, Module};

#[derive(Default)]
struct Encoder(Sha256);

impl Hasher for Encoder {
    fn write(&mut self, bytes: &[u8]) {
        self.0.bytes(bytes);
    }

    fn finish(&self) -> u64 {
        unreachable!("use the full digest")
    }
}

pub(crate) type Tree = BTreeMap<String, (u32, Option<[u8; 32]>)>;

/// Only the sandbox's input mounts can be links. Never walk a link in a module cache.
pub(crate) fn tree(root: &Path, source: bool) -> io::Result<Tree> {
    match root.symlink_metadata() {
        Err(e) if e.kind() == io::ErrorKind::NotFound && !source => return Ok(Tree::new()),
        Ok(m) if !m.is_symlink() => walk(root, source),
        _ => Err(io::Error::other("missing or linked folder")),
    }
}

fn walk(root: &Path, source: bool) -> io::Result<Tree> {
    if !root.metadata()?.is_dir() {
        return Err(io::Error::other("not a directory"));
    }
    let mut tree = Tree::new();
    let mut open = vec![PathBuf::new()];
    while let Some(name) = open.pop() {
        let path = if name.as_os_str().is_empty() { root.to_owned() } else { root.join(&name) };
        let entry = path.symlink_metadata()?;
        let linked = entry.is_symlink();
        let meta = if linked && (source || name.as_os_str().is_empty()) {
            path.metadata()?
        } else {
            entry
        };
        let digest = if meta.is_dir() && (!linked || name.as_os_str().is_empty()) {
            for entry in path.read_dir()? {
                open.push(name.join(entry?.file_name()));
            }
            None
        } else if meta.is_file() {
            Some(Sha256::digest(&fs::read(&path)?).0)
        } else {
            return Err(io::Error::other("linked or special file"));
        };
        let key = name
            .into_os_string()
            .into_string()
            .map_err(|_| io::Error::other("file name"))?;
        let link = if linked { 0o10000 } else { 0 };
        tree.insert(key, (link | (meta.permissions().mode() & 0o7777), digest));
    }
    Ok(tree)
}

pub(crate) fn name(project: &Project, own: &Path, threads: usize, limits: &str) -> Option<String> {
    if !build_is_identified() || std::env::vars_os().any(|(k, _)| k.as_encoded_bytes().starts_with(b"ANTT_")) {
        return None;
    }
    let Project {
        folders,
        hashed,
        whole,
        axioms,
        caches,
        interfaces,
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
    let Hashed {
        libraries: texts,
        changed,
    } = hashed;
    if !problems.is_empty() || !axioms.is_empty() || changed.get().is_some() {
        return None;
    }
    let mut encoder = Encoder::default();
    let to = &mut encoder;
    (
        "question-2",
        kernel_id(),
        std::env::consts::OS,
        std::env::consts::ARCH,
        threads,
        limits,
        antt_terms::STACK_BYTES,
        antt_meter::default_limit()?,
        antt_meter::default_limit_with_swap()?,
        antt_terms::address_space_limit(),
        std::thread::available_parallelism().ok()?.get(),
    )
        .hash(to);
    // Both the judge and the value allocator also take the smaller of DATA and AS.
    // Do not let unavailable procfs, or another platform without that evidence, supply.
    if cfg!(target_os = "linux") {
        let all = fs::read_to_string("/proc/self/limits").ok()?;
        for label in ["Max address space", "Max data size", "Max stack size", "Max processes", "Max open files"] {
            all.lines().find(|line| line.starts_with(label))?;
        }
        all.hash(to);
    } else if !cfg!(test) {
        return None;
    }
    let parent = own.parent()?;
    if !parent.as_os_str().is_empty() && !parent.metadata().ok()?.is_dir() {
        return None;
    }
    (own.as_os_str().as_encoded_bytes(), tree(own, false).ok()?).hash(to);
    (
        texts,
        whole,
        records,
        shared,
        passed_on,
        exports,
        held_back,
        reported_alone,
        indirect,
    )
        .hash(to);
    (
        computed,
        described,
        redirects,
        floors,
        homes,
        stand_in_tables,
        typed_by,
        greater_number,
        has_few_mounts,
        leaves_no_files,
    )
        .hash(to);
    folders.len().hash(to);
    for (name, folder) in folders {
        texts.get(name)?;
        (name, folder.as_os_str().as_encoded_bytes(), walk(folder, true).ok()?).hash(to);
    }
    caches.len().hash(to);
    for cache in caches {
        (cache.as_os_str().as_encoded_bytes(), walk(cache, false).ok()?).hash(to);
    }
    interfaces.len().hash(to);
    for (interface, passed) in interfaces {
        (interface.stated_hash(), passed).hash(to);
    }
    libraries.len().hash(to);
    for Library {
        name,
        source,
        roots,
        sum_of_roots,
        sees,
        identities,
    } in libraries
    {
        if !identities.lock().ok()?.is_empty() {
            return None;
        }
        (name, roots, sum_of_roots, sees, std::mem::discriminant(source)).hash(to);
        match source {
            Source::Files(Files(all)) => {
                all.len().hash(to);
                for (suffix, files) in all {
                    (suffix, files.len()).hash(to);
                    for File {
                        text,
                        location_id: _,
                        is_lemma,
                    } in files
                    {
                        (text, is_lemma).hash(to);
                    }
                }
            }
            Source::Module(it) => module(it, to),
            Source::Pieces(_) => return None,
            Source::Interface => {}
        }
    }
    Some(encoder.0.finish().to_hex())
}
fn module(module: &Module, to: &mut Encoder) {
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
    (
        path,
        has_level,
        instance,
        floor,
        has_no_line,
        below,
        direct,
        cited_floors,
        greater_number,
    )
        .hash(to);
    (
        authors,
        folders,
        small,
        signature,
        imports,
        opened,
        used,
        passed_on,
        passed_on_with_no_level,
    )
        .hash(to);
    (unfolded, withheld, authors_imports, has_wrong_parts).hash(to);
    definitions.len().hash(to);
    definitions.iter().for_each(|it| definition(it, to));
}

fn definition(definition: &Definition, to: &mut Encoder) {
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
    (
        name,
        opaque,
        location_id,
        signature,
        numbered,
        names_levels,
        numbers,
        cited,
        snippets,
    )
        .hash(to);
    (ty, body).hash(to);
}

#[cfg(test)]
mod fields;
#[cfg(test)]
pub(crate) mod tests;
