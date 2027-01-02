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
use std::time::SystemTime;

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

/// What this process has left in a folder.
struct Left {
    /// By these questions. Each began with what the one before had left, and the first with nothing.
    names: Vec<Digest>,
    /// All that was there after the last.
    below: Below,
}

static LEFT: Mutex<BTreeMap<PathBuf, Left>> = Mutex::new(BTreeMap::new());

/// Each file and folder below another, by its place there. A file has its length, and when it was last changed.
type Below = BTreeMap<PathBuf, Option<(u64, SystemTime)>>;

impl Own {
    pub(super) fn of(folder: &Path, leaves: &Leaves) -> io::Result<Own> {
        let below = below(folder)?;
        let mut found = files_in(&below);
        let is_of_logic = matches!(leaves, Leaves::Cache);
        if is_of_logic {
            found.remove(Path::new(HOSTS));
        }
        let mut left = LEFT.lock().unwrap_or_else(PoisonError::into_inner);
        if found.is_empty() {
            left.remove(folder);
            // Whether any other check is accepted, and what it leaves, can hang on whether its folder has anything at all.
            return Ok(if below.is_empty() || is_of_logic { Own::Nothing } else { Own::Unknown });
        }
        // Somebody may have changed it since. A check refuses a folder in which a mark says that antt had a fault.
        if let Some(it) = left.get(folder).filter(|it| it.below == below) {
            return Ok(Own::After(it.names.clone()));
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
        match earlier.zip(question).zip(below(folder).ok()) {
            Some(((mut names, name), below)) => {
                names.push(name);
                left.insert(folder.to_path_buf(), Left { names, below });
            }
            None => _ = left.remove(folder),
        }
    }
}

/// Their places in the folder.
pub(super) fn files_below(folder: &Path) -> io::Result<BTreeSet<PathBuf>> {
    below(folder).map(|it| files_in(&it))
}

fn files_in(below: &Below) -> BTreeSet<PathBuf> {
    below.iter().filter(|it| it.1.is_some()).map(|it| it.0.clone()).collect()
}

/// A folder that isn't there has nothing. It fails if something there is neither a file nor a folder, since opening that could do
/// anything.
fn below(folder: &Path) -> io::Result<Below> {
    let (mut found, mut open) = (Below::new(), vec![PathBuf::new()]);
    while let Some(below) = open.pop() {
        let entries = match folder.join(&below).read_dir() {
            Err(error) if error.kind() == io::ErrorKind::NotFound && below.as_os_str().is_empty() => break,
            entries => entries?,
        };
        for entry in entries {
            let entry = entry?;
            let place = below.join(entry.file_name());
            if entry.file_type()?.is_dir() {
                open.push(place.clone());
                found.insert(place, None);
                continue;
            }
            let its = std::fs::metadata(entry.path())?;
            if !its.is_file() {
                let what = format!("{} is no file", entry.path().display());
                return Err(io::Error::new(io::ErrorKind::InvalidInput, what));
            }
            found.insert(place, Some((its.len(), its.modified()?)));
        }
    }
    Ok(found)
}
