// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! What antt finds in the folder that a check writes in. It trusts the checked files there, so they are part of the question.

use std::collections::BTreeMap;
use std::collections::BTreeSet;
use std::fmt;
use std::io;
use std::path::Path;
use std::path::PathBuf;
use std::sync::Mutex;
use std::sync::PoisonError;

use antt_text::hash::Digest;

use crate::check::Leaves;
use crate::check::question::folder::Folder;
use crate::check::question::folder::LIST;

/// The host says there for which logic it began the folder, before it asks for anything. Only a check of whole folders has it.
pub(super) const HOSTS: &str = "begun";

pub(super) enum Own {
    Nothing,
    /// What these questions have left, one after another. antt accepted each.
    After(Vec<Digest>),
    /// All that an earlier step has left, by the sum of its list.
    Listed(Digest),
    Unknown,
}

impl fmt::Display for Own {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Own::Nothing => f.write_str("nothing"),
            Own::After(names) => names.iter().try_for_each(|it| write!(f, "after {} ", it.to_hex())),
            Own::Listed(sum) => write!(f, "listed {}", sum.to_hex()),
            Own::Unknown => f.write_str("unknown"),
        }
    }
}

/// By folder, the questions of which this process has left something there. Each began with what the one before had left, and
/// the first with nothing.
static LEFT: Mutex<BTreeMap<PathBuf, Vec<Digest>>> = Mutex::new(BTreeMap::new());

impl Own {
    pub(super) fn of(folder: &Path, leaves: &Leaves) -> io::Result<Own> {
        let mut found = files_below(folder)?;
        let is_of_logic = matches!(leaves, Leaves::Cache);
        if is_of_logic {
            found.remove(Path::new(HOSTS));
        }
        let mut left = LEFT.lock().unwrap_or_else(PoisonError::into_inner);
        if found.is_empty() {
            left.remove(folder);
            // Whether any other check is accepted, and what it leaves, can hang on whether its folder has anything at all.
            let has_any = folder.read_dir().is_ok_and(|mut it| it.next().is_some());
            return Ok(if has_any && !is_of_logic { Own::Unknown } else { Own::Nothing });
        }
        if let Some(names) = left.get(folder) {
            return Ok(Own::After(names.clone()));
        }
        found.remove(Path::new(LIST));
        let listed = Folder::open(folder).ok().filter(|it| it.has_just(&found));
        Ok(listed.map_or(Own::Unknown, |it| Own::Listed(it.sum())))
    }

    /// Notes the question that was just asked over this, if antt accepted it and its name stands for all that it read. Otherwise
    /// nobody can say by a name what the folder has now.
    pub(super) fn then(self, folder: &Path, question: Option<Digest>) {
        let mut left = LEFT.lock().unwrap_or_else(PoisonError::into_inner);
        let earlier = match self {
            Own::Nothing => Some(Vec::new()),
            Own::After(names) => Some(names),
            Own::Listed(_) | Own::Unknown => None,
        };
        match earlier.zip(question) {
            Some((mut names, name)) => {
                names.push(name);
                left.insert(folder.to_path_buf(), names);
            }
            None => _ = left.remove(folder),
        }
    }
}

/// Their places in the folder. One that isn't there has none. It fails if something there is neither a file nor a folder, since
/// opening that could do anything.
pub(super) fn files_below(folder: &Path) -> io::Result<BTreeSet<PathBuf>> {
    let (mut found, mut open) = (BTreeSet::new(), vec![PathBuf::new()]);
    while let Some(below) = open.pop() {
        let entries = match folder.join(&below).read_dir() {
            Err(error) if error.kind() == io::ErrorKind::NotFound && below.as_os_str().is_empty() => break,
            entries => entries?,
        };
        for entry in entries {
            let entry = entry?;
            let place = below.join(entry.file_name());
            if entry.file_type()?.is_dir() {
                open.push(place);
            } else if std::fs::metadata(entry.path())?.is_file() {
                found.insert(place);
            } else {
                let what = format!("{} is no file", entry.path().display());
                return Err(io::Error::new(io::ErrorKind::InvalidInput, what));
            }
        }
    }
    Ok(found)
}
