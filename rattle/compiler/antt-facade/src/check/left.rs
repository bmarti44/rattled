// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! What checks leave in a cache, which is the one thing that may be removed there.
//!
//! No file says who made it, so each is known by its place and the form of its name, as antt's `Cache` and this crate give them.
//! Whatever else lies there is somebody's own, such as a source beside an output. antt replaces the folder `carried` whole, and
//! a check that begins again wants an empty cache, so no check uses a folder that has more than these.

use std::fs::File;
use std::io::Error;
use std::io::ErrorKind;
use std::io::Result;
use std::io::Write;
use std::path::Path;
use std::path::PathBuf;
use std::time::UNIX_EPOCH;

#[derive(Clone, Copy)]
enum Place {
    Cache,
    /// The second place of a module that has holes.
    WithoutHoles,
    Records,
    Carried,
    /// Of parts that came when their process was killed. Those that went are as [`Place::Carried`].
    Coming,
    /// Of the names that are too long, with how such a file ends.
    Long(&'static [&'static str]),
}

/// Besides the modules. All but the first two are this crate's or the compiler's, and a step may begin over the logic step's.
const IN_CACHE: [&str; 9] = [
    "judged",
    "judged-with-holes",
    "begun",
    "fault",
    "filed-modules",
    "libraries",
    "link-records",
    super::no_files::MARK,
    ".rattled-files",
];

impl Place {
    fn endings(self) -> &'static [&'static str] {
        match self {
            Place::Cache | Place::WithoutHoles => &[".oantt"],
            Place::Records => &[".decls.oantt"],
            Place::Carried => &[".oantt", ".rests"],
            Place::Coming => &[],
            Place::Long(endings) => endings,
        }
    }

    fn folder(self, name: &str) -> Option<Place> {
        match (self, name) {
            (Place::Cache | Place::Coming, "carried") => Some(Place::Carried),
            (Place::Cache, "records") => Some(Place::Records),
            (Place::Cache, "without-holes") => Some(Place::WithoutHoles),
            (Place::Coming | Place::Long(_), _) => None,
            (_, "long") => Some(Place::Long(self.endings())),
            (Place::Cache, _) if name.strip_prefix("run-").is_some_and(is_decimal) => Some(Place::Cache),
            (Place::Cache, _) => match before_numbers(name)? {
                "carried.new" => Some(Place::Coming),
                "carried.old" => Some(Place::Carried),
                _ => None,
            },
            _ => None,
        }
    }

    fn has_file(self, name: &str) -> bool {
        // A process that was killed can leave what it had yet to rename.
        let name = before_numbers(name).and_then(|it| it.strip_suffix(".tmp")).unwrap_or(name);
        let mut stems = self.endings().iter().filter_map(|it| name.strip_suffix(it));
        match self {
            Place::Cache if IN_CACHE.contains(&name) => true,
            // The logic step writes its two files here, and names each as one that it has yet to rename.
            Place::Cache if matches!(before_partial(name), Some("begun" | "libraries")) => true,
            Place::Records if name == "built-in" => true,
            Place::Carried if name == "sum" => true,
            Place::Long(_) => stems.any(|it| it.len() == 64 && is_hex(it)),
            _ => stems.any(|it| !it.is_empty()),
        }
    }
}

/// What a process's number and a time in hex follow.
fn before_numbers(name: &str) -> Option<&str> {
    let (rest, time) = name.rsplit_once('.')?;
    let (rest, process) = rest.rsplit_once('.')?;
    (is_decimal(process) && !time.is_empty() && is_hex(time)).then_some(rest)
}

/// What the compiler puts a number and this ending after.
fn before_partial(name: &str) -> Option<&str> {
    let (rest, number) = name.strip_suffix(".partial")?.rsplit_once('.')?;
    is_decimal(number).then_some(rest)
}

fn is_decimal(text: &str) -> bool {
    !text.is_empty() && text.bytes().all(|it| it.is_ascii_digit())
}

fn is_hex(text: &str) -> bool {
    text.bytes().all(|it| matches!(it, b'0'..=b'9' | b'a'..=b'f'))
}

/// Lists what lies in a cache, each folder before what it has, and whether it is a folder. Fails at anything that no check
/// leaves there.
pub(super) fn in_cache(cache: &Path) -> Result<Vec<(PathBuf, bool)>> {
    let mut all = Vec::new();
    let mut open = vec![(cache.to_path_buf(), Place::Cache)];
    while let Some((folder, place)) = open.pop() {
        let entries = match folder.read_dir() {
            Err(error) if error.kind() == ErrorKind::NotFound => continue,
            entries => entries?,
        };
        for entry in entries {
            let entry = entry?;
            let (path, kind, name) = (entry.path(), entry.file_type()?, entry.file_name());
            let name = name.to_str().unwrap_or_default();
            let inside = if kind.is_dir() { place.folder(name) } else { None };
            if inside.is_none() && (kind.is_dir() || kind.is_symlink() || !place.has_file(name)) {
                return Err(Error::other(format!("no check left {} there", path.display())));
            }
            open.extend(inside.map(|it| (path.clone(), it)));
            all.push((path, kind.is_dir()));
        }
    }
    Ok(all)
}

/// Removes that and nothing else, unless antt had a fault there. A file that comes meanwhile stays, and so does its folder.
pub(super) fn remove_from(cache: &Path) -> Result<()> {
    match cache.symlink_metadata() {
        Err(error) if error.kind() == ErrorKind::NotFound => return Ok(()),
        Err(error) => return Err(error),
        Ok(found) if !found.is_dir() => return Err(ErrorKind::NotADirectory.into()),
        Ok(_) => {}
    }
    if cache.join(super::FAULT).try_exists()? {
        return Ok(());
    }
    for (path, is_folder) in in_cache(cache)?.into_iter().rev() {
        match is_folder {
            true => std::fs::remove_dir(path)?,
            false => std::fs::remove_file(path)?,
        }
    }
    Ok(())
}

/// Writes one of this crate's files there. It gets its name in one step, so no link and no other name of an old file leads the
/// bytes elsewhere. Until then it is called as antt calls its own.
pub(super) fn put(path: &Path, bytes: &[u8]) -> Result<()> {
    let time = UNIX_EPOCH.elapsed().map_or(0, |it| it.as_nanos());
    let mut new = path.as_os_str().to_owned();
    new.push(format!(".tmp.{}.{time:x}", std::process::id()));
    let mut file = File::create_new(&new)?;
    let outcome = file.write_all(bytes).and_then(|()| std::fs::rename(&new, path));
    if outcome.is_err() {
        _ = std::fs::remove_file(new);
    }
    outcome
}

#[cfg(test)]
mod tests {
    use super::*;
    use antt_elab::session::Cache;
    use antt_elab::session::FileBelow;

    fn found(cache: &Path, file: &Path) -> Result<Vec<(PathBuf, bool)>> {
        _ = std::fs::remove_dir_all(cache);
        std::fs::create_dir_all(file.parent().unwrap()).unwrap();
        std::fs::write(file, []).unwrap();
        in_cache(cache)
    }

    /// Asks antt itself for its places, so that this fails if one of them moves.
    #[test]
    fn every_place_of_antts_is_known() {
        let dir = std::env::temp_dir().join(format!("antt-facade-{}-places", std::process::id()));
        let cache = Cache { dir: dir.clone(), threads: 0 };
        let mut files = vec![cache.judged_path(), cache.judged_with_holes_path(), dir.join("records/built-in")];
        for name in ["Own", "Rattle-app-crate.proofs.Inner'.α?", &"Long.".repeat(60)] {
            files.extend([cache.path_of(name), cache.records_path_of(name)]);
            let below = [FileBelow::Checked(name), FileBelow::Records(name), FileBelow::Part(name), FileBelow::Rests(name)];
            files.extend(below.map(|it| it.place_in(&dir)));
        }
        files.push(FileBelow::Sum.place_in(&dir));
        files.extend(cache.folders().map(|it| it.join(format!("{}.oantt", "0a".repeat(32)))).into_iter().filter(|it| {
            !it.starts_with(dir.join("records"))
        }));

        for file in &files {
            let inside = file.strip_prefix(&dir).unwrap();
            let temporary = PathBuf::from(format!("{}.tmp.4711.18a3f", inside.display()));
            for inside in [inside, &temporary, &Path::new("run-12").join(inside)] {
                let all = found(&dir, &dir.join(inside)).unwrap_or_else(|error| panic!("{error}"));
                assert_eq!(all.len(), inside.components().count());
                remove_from(&dir).unwrap();
                assert_eq!(dir.read_dir().unwrap().count(), 0);
            }
        }
        for folder in ["carried.old.4711.18a3f", "carried.new.4711.18a3f/carried"] {
            assert!(found(&dir, &dir.join(folder).join("Own.rests")).is_ok());
        }
        // From a logic step that was killed.
        for file in ["begun.0.partial", "libraries.12.partial"] {
            assert!(found(&dir, &dir.join(file)).is_ok());
        }
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn what_a_link_leads_to_is_never_written() {
        let dir = std::env::temp_dir().join(format!("antt-facade-{}-put", std::process::id()));
        _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir(&dir).unwrap();
        let (notes, file) = (dir.join("notes"), dir.join("fault"));
        std::fs::write(&notes, "mine").unwrap();
        let links: [fn(&Path, &Path) -> Result<()>; 2] =
            [|from, to| std::fs::hard_link(from, to), |from, to| std::os::unix::fs::symlink(from, to)];
        for link in links {
            link(&notes, &file).unwrap();
            put(&file, b"new").unwrap();
            assert_eq!(std::fs::read(&notes).unwrap(), b"mine");
            assert_eq!(std::fs::read(&file).unwrap(), b"new");
            std::fs::remove_file(&file).unwrap();
        }
        // If it can't get its name, nothing is left of it.
        std::fs::create_dir(&file).unwrap();
        assert!(put(&file, b"new").is_err());
        assert_eq!(dir.read_dir().unwrap().count(), 2);
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn what_is_somebodys_own_stays() {
        let dir = std::env::temp_dir().join(format!("antt-facade-{}-own", std::process::id()));
        let others = [
            "source.rt", "notes", ".oantt", "Own.oantt.old", "Own.oantt.tmp.x.18a3f", "judged.txt", "sum", "carried.new.1.a/Own.oantt",
            "carried/source.rt", "carried/judged", "records/Own.oantt", "records/sum", "long/Own.oantt", "long/long/Own.oantt",
            "begun.partial", "begun.x.partial", "notes.0.partial", "Own.oantt.0.partial", "carried/begun.0.partial",
            "run-/Own.oantt", "run-0/source.rt", "src/Own.oantt", "carried.old.x.1/Own.oantt", "without-holes/notes",
        ];
        for name in others {
            let file = dir.join(name);
            let error = found(&dir, &file).expect_err(name).to_string();
            assert!(error.contains(dir.to_str().unwrap()), "{error}");
            std::fs::write(dir.join("Own.oantt"), []).unwrap();
            assert!(remove_from(&dir).is_err() && file.exists() && dir.join("Own.oantt").exists(), "{name}");
        }

        // A link may lead to a source, whatever its name is.
        _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        for (name, to) in [("Own.oantt", "../source.rt"), ("carried", "..")] {
            std::os::unix::fs::symlink(to, dir.join(name)).unwrap();
            assert!(in_cache(&dir).is_err());
            std::fs::remove_file(dir.join(name)).unwrap();
        }
        assert!(in_cache(&dir).unwrap().is_empty());
        std::fs::remove_dir(&dir).unwrap();
        assert!(in_cache(&dir).unwrap().is_empty());
    }
}
