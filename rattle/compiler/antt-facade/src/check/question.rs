// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! What a check asks antt, as bytes.
//!
//! A finished project has two parts. The [`Question`] has all that a yes can hang on, with a sum in place of each large value. The
//! [`Places`] have those values and the rest: where the files are, the host's location ids, and what the check only hands on. Both
//! together make a new project that asks the same, and a sum over all of both projects shows whether the bytes have left anything out.
//!
//! No answer is kept so far, and none is taken. [`both`] asks both ways and ends the process if they differ.

mod answer;
pub(crate) mod both;
mod bytes;
pub(crate) mod fixed;
pub(crate) mod folder;
mod marks;
mod own;
mod parts;
mod sum;

#[cfg(test)]
mod tests;

use std::collections::BTreeMap;
use std::collections::BTreeSet;
use std::ffi::OsString;
use std::hash::Hash;
use std::path::PathBuf;
use std::sync::Arc;

use antt_elab::artifact::build_is_identified;
use antt_elab::artifact::kernel_id;
use antt_text::hash::Digest;
use antt_text::hash::Sha256;

use crate::check::Leaves;
use crate::check::hashed::Hashed;
use crate::check::hashed::Texts;
use crate::floors::Floors;
use crate::handles::Handles;
use crate::interface::Interface;
use crate::library::Source;
use crate::pieces::homes::Homes;
use crate::pieces::homes::Listed;
use crate::project::Project;
use crate::records::IN_CACHE;
use crate::records::Records;

use bytes::AsBytes;
use bytes::Reader;
use bytes::Writer;
use fixed::Fixed;
use folder::Folder;
use own::Own;
use sum::Sums;

/// Raise it when bytes come to mean something else than before.
const FORMAT: u32 = 1;

pub(super) struct Question {
    bytes: Vec<u8>,
    sums: Sums,
    name: Digest,
    /// Something that antt reads and the bytes don't name, if there is any. No answer could be kept then.
    unnamed: Option<String>,
}

/// These go into the new project as they were. If a yes can hang on one, the question has its sum.
struct Places {
    folders: Vec<PathBuf>,
    texts: Vec<Arc<Fixed<Texts>>>,
    homes: Vec<Arc<Fixed<Listed>>>,
    caches: Vec<PathBuf>,
    /// Those of the caches that have a list.
    lists: Vec<Option<Arc<Folder>>>,
    interfaces: Vec<Arc<Interface>>,
    /// Nothing if they are part of the question.
    records: Option<Records>,
    location_ids: Vec<u32>,
    handles: Handles,
}

impl Question {
    /// Takes a finished project apart. If that can't be done, the error says why, and the project itself has to do.
    fn of(project: &Project, own: &Own) -> Result<(Question, Places), String> {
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
            handles,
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
        if !problems.is_empty() {
            return Err("it has a problem already".to_string());
        }
        // What antt infers in or beneath an axiom's statement may differ from one check to the next.
        if !axioms.is_empty() {
            return Err("it may rest on an axiom".to_string());
        }
        if libraries.iter().any(|it| matches!(it.source, Source::Pieces(_))) {
            return Err("it is divided already".to_string());
        }

        let (names, folders): (Vec<_>, Vec<_>) = folders.iter().cloned().unzip();
        let opened = Vec::from_iter(caches.iter().map(|it| Folder::open(it).map(Arc::new)));
        let lists = Vec::from_iter(opened.iter().map(|it| it.as_ref().ok().map(|it| it.sum())));
        let is_linked = matches!(Leaves::of(project), Leaves::Nothing);

        let mut to = Writer::default();
        FORMAT.write(&mut to);
        kernel_id().write(&mut to);
        own.to_string().write(&mut to);
        names.write(&mut to);
        let texts = &hashed.libraries;
        sums_of(texts).write(&mut to);
        whole.write(&mut to);
        lists.write(&mut to);
        Vec::from_iter(interfaces.iter().map(|(it, is_passed_on)| (it.stated_hash(), *is_passed_on))).write(&mut to);
        shared.write(&mut to);
        passed_on.write(&mut to);
        is_linked.then(|| records.clone()).write(&mut to);
        libraries.write(&mut to);
        exports.write(&mut to);
        held_back.write(&mut to);
        reported_alone.write(&mut to);
        indirect.write(&mut to);
        computed.write(&mut to);
        described.write(&mut to);
        redirects.write(&mut to);
        floors.encode().write(&mut to);
        sums_of(&homes.0).write(&mut to);
        stand_in_tables.write(&mut to);
        typed_by.write(&mut to);
        greater_number.write(&mut to);
        has_few_mounts.write(&mut to);
        leaves_no_files.write(&mut to);

        let sums = Sums::of(project, &lists);
        let mut name = Sha256::new();
        name.bytes(&to.bytes);
        name.bytes(&sums.whole().0);
        let unheld = names.iter().find(|it| !texts.contains_key(*it));
        let question = Question {
            sums,
            name: name.finish(),
            unnamed: unheld
                .map(|it| format!("the files of {it}"))
                .or_else(|| unlisted(&opened, records))
                .or_else(|| matches!(own, Own::Unknown).then(|| "what the step's own folder has".to_string()))
                .or_else(|| (!build_is_identified()).then(|| "which build antt is".to_string()))
                .or_else(|| variable(std::env::vars_os().map(|it| it.0))),
            bytes: to.bytes,
        };
        let places = Places {
            folders,
            texts: texts.values().cloned().collect(),
            homes: homes.0.values().cloned().collect(),
            caches: caches.clone(),
            lists: opened.into_iter().map(Result::ok).collect(),
            interfaces: interfaces.iter().map(|it| it.0.clone()).collect(),
            records: (!is_linked).then(|| records.clone()),
            location_ids: to.location_ids,
            handles: handles.clone(),
        };
        Ok((question, places))
    }

    /// Builds the new project. It has to ask the same as the old one.
    fn project(&self, places: Places) -> Result<Project, String> {
        let project = self.read(places).ok_or("the bytes of a question can't be read")?;
        let list_of = |path| project.hashed.caches.get(path).map(|it| it.sum());
        let lists = Vec::from_iter(project.caches.iter().map(list_of));
        match self.sums.difference(&Sums::of(&project, &lists)) {
            None => Ok(project),
            Some(field) => Err(format!("the bytes of a question lack some of the project's `{field}`")),
        }
    }

    /// In the order of [`Question::of`].
    fn read(&self, places: Places) -> Option<Project> {
        let mut from = Reader::new(&self.bytes, places.location_ids);
        let from = &mut from;
        let is_written_here = u32::read(from)? == FORMAT && String::read(from)? == kernel_id();
        let _own = String::read(from)?;

        let names = Vec::<String>::read(from)?;
        let has_all = names.len() == places.folders.len();
        let folders = Vec::from_iter(names.into_iter().zip(places.folders));
        let mut hashed = Hashed::default();
        hashed.libraries = named(from, places.texts)?;
        let whole = AsBytes::read(from)?;
        let lists = places.caches.iter().cloned().zip(places.lists);
        hashed.caches = lists.filter_map(|(path, list)| Some((path, list?))).collect();
        let _lists = Vec::<Option<Digest>>::read(from)?;
        let stated = Vec::<(Digest, bool)>::read(from)?;
        let has_all = has_all && stated.len() == places.interfaces.len();

        let project = Project {
            folders,
            hashed,
            whole,
            axioms: BTreeMap::new(),
            caches: places.caches,
            interfaces: places.interfaces.into_iter().zip(stated.into_iter().map(|it| it.1)).collect(),
            looking_for_damage: Vec::new(),
            shared: AsBytes::read(from)?,
            passed_on: AsBytes::read(from)?,
            records: Option::read(from)?.or(places.records)?,
            libraries: AsBytes::read(from)?,
            exports: AsBytes::read(from)?,
            held_back: AsBytes::read(from)?,
            reported_alone: AsBytes::read(from)?,
            indirect: AsBytes::read(from)?,
            computed: AsBytes::read(from)?,
            described: AsBytes::read(from)?,
            handles: places.handles,
            redirects: AsBytes::read(from)?,
            floors: Floors::decode(&String::read(from)?)?,
            homes: Homes(named(from, places.homes)?),
            stand_in_tables: AsBytes::read(from)?,
            typed_by: AsBytes::read(from)?,
            greater_number: AsBytes::read(from)?,
            has_few_mounts: AsBytes::read(from)?,
            leaves_no_files: AsBytes::read(from)?,
            problems: Vec::new(),
        };
        let is_read = from.rest.is_empty() && from.location_ids.len() == 0;
        (is_written_here && has_all && is_read).then_some(project)
    }
}

fn sums_of<T: Hash>(all: &BTreeMap<String, Arc<Fixed<T>>>) -> BTreeMap<String, Digest> {
    all.iter().map(|(name, it)| (name.clone(), it.sum())).collect()
}

/// The values, under the names that [`sums_of`] gave. Nothing if they aren't as many.
fn named<T>(from: &mut Reader<'_>, all: Vec<Arc<T>>) -> Option<BTreeMap<String, Arc<T>>> {
    let sums = BTreeMap::<String, Digest>::read(from)?;
    (sums.len() == all.len()).then(|| sums.into_keys().zip(all).collect())
}

/// A checked folder that can't be read by a list, or whose records the project lacks.
fn unlisted(opened: &[Result<Arc<Folder>, String>], records: &Records) -> Option<String> {
    opened.iter().find_map(|folder| {
        let folder = match folder {
            Ok(folder) => folder,
            Err(why) => return Some(format!("the files of a checked folder: {why}")),
        };
        let mut own = Records::default();
        own.take_from(&folder.bytes(IN_CACHE.as_ref()).unwrap_or_default());
        let has_them = !own.0.is_empty() && own.0.is_subset(&records.0);
        (!has_them).then(|| "a checked folder's records".to_string())
    })
}

/// antt has some for its own tests. A step gets none.
fn variable(names: impl Iterator<Item = OsString>) -> Option<String> {
    let names = names.map(|it| it.to_string_lossy().into_owned());
    let its = BTreeSet::from_iter(names.filter(|it| it.starts_with("ANTT_")));
    its.first().map(|it| format!("the variable {it}"))
}
