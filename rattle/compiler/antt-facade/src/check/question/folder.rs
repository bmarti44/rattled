// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A folder that an earlier step checked, as a question names it: by one list of its files, each after its SHA-256.
//!
//! antt opens none of these files. It asks a [`Folder`], which reads the whole file, compares it with the list, and hands on
//! the very bytes that it compared. A checked file has sums of its own, but whoever changes it can bring those up to date.

use std::collections::BTreeMap;
use std::collections::BTreeSet;
use std::io;
use std::io::Cursor;
use std::io::Read;
use std::path::Path;
use std::path::PathBuf;
use std::sync::OnceLock;
use std::sync::atomic::AtomicU64;
use std::sync::atomic::Ordering;
use std::time::Instant;

use antt_elab::session::Archive;
use antt_elab::session::Cache;
use antt_elab::session::FileBelow;
use antt_text::hash::Digest;
use antt_text::hash::Sha256;

use crate::check::filed;
use crate::records::IN_CACHE;

/// The list's name in its folder. Its lines are those of `sha256sum`.
pub(super) const LIST: &str = "files-by-sum";

/// Between a file's SHA-256 and its place.
const GAP: &str = "  ";

#[derive(Debug)]
pub(crate) struct Folder {
    dir: PathBuf,
    /// The list's own.
    sum: Digest,
    files: BTreeMap<PathBuf, Digest>,
    /// The first of its files that wasn't as listed. antt may go on without a file, so this fails the check.
    changed: OnceLock<String>,
    /// How many bytes were compared, and the microseconds that all threads took for that.
    compared: AtomicU64,
    took: AtomicU64,
}

impl Folder {
    /// It fails if the folder has no list that antt could go by.
    pub(super) fn open(dir: &Path) -> Result<Folder, String> {
        let list = std::fs::read(dir.join(LIST)).map_err(|error| format!("{LIST}: {error}"))?;
        let mut files = BTreeMap::new();
        for line in str::from_utf8(&list).map_err(|error| format!("{LIST}: {error}"))?.lines() {
            let read = line.split_once(GAP).and_then(|(sum, place)| Some((digest_from(sum)?, place)));
            let (sum, place) = read.ok_or_else(|| format!("{LIST} has the line {line:?}"))?;
            // Of what an earlier step carried, only its hashes are read here. A part would need its module's name.
            if place.starts_with("carried/") && place.ends_with(".oantt") {
                return Err(format!("it has the part {place}"));
            }
            if files.insert(PathBuf::from(place), sum).is_some() {
                return Err(format!("{LIST} has {place} twice"));
            }
        }
        Ok(Folder {
            dir: dir.to_path_buf(),
            sum: Sha256::digest(&list),
            files,
            changed: OnceLock::new(),
            compared: AtomicU64::new(0),
            took: AtomicU64::new(0),
        })
    }

    pub(super) fn sum(&self) -> Digest {
        self.sum
    }

    /// Whether these are all its files, and each is as listed.
    pub(super) fn has_just(&self, places: &BTreeSet<PathBuf>) -> bool {
        self.files.keys().eq(places) && places.iter().all(|it| self.bytes(it).is_ok())
    }

    pub(super) fn compared(&self) -> String {
        let [bytes, took] = [&self.compared, &self.took].map(|it| it.load(Ordering::Relaxed));
        format!("compared {bytes} bytes of a checked folder in {took} us")
    }

    pub(crate) fn intact(&self) -> Result<(), String> {
        self.changed.get().map_or(Ok(()), |place| {
            let dir = self.dir.display();
            Err(format!("{dir}/{place} isn't the file that {dir}/{LIST} names"))
        })
    }

    /// The bytes of a file, if they are as listed.
    pub(super) fn bytes(&self, place: &Path) -> io::Result<Vec<u8>> {
        // antt asks for more than a folder has, and does without.
        let sum = self.files.get(place).ok_or(io::ErrorKind::NotFound)?;
        let bytes = std::fs::read(self.dir.join(place)).ok().filter(|it| self.sum_of(it) == *sum);
        bytes.ok_or_else(|| {
            self.changed.get_or_init(|| place.display().to_string());
            io::ErrorKind::InvalidData.into()
        })
    }

    fn sum_of(&self, bytes: &[u8]) -> Digest {
        let began = Instant::now();
        let sum = Sha256::digest(bytes);
        self.compared.fetch_add(bytes.len() as u64, Ordering::Relaxed);
        self.took.fetch_add(began.elapsed().as_micros() as u64, Ordering::Relaxed);
        sum
    }

    fn bytes_of(&self, file: FileBelow<'_>) -> io::Result<Vec<u8>> {
        self.bytes(&file.place_in(Path::new("")))
    }
}

impl Archive for Folder {
    fn open(&self, file: FileBelow<'_>) -> io::Result<(u64, Box<dyn Read + '_>)> {
        let bytes = self.bytes_of(file)?;
        Ok((bytes.len() as u64, Box::new(Cursor::new(bytes))))
    }

    fn open_from(&self, file: FileBelow<'_>, from: u64) -> io::Result<Box<dyn Read + '_>> {
        let mut bytes = Cursor::new(self.bytes_of(file)?);
        bytes.set_position(from);
        Ok(Box::new(bytes))
    }

    /// [`Folder::open`] takes no folder with any.
    fn parts(&self) -> Vec<String> {
        Vec::new()
    }
}

/// Lists what a check of whole folders has left in its cache. The host's own files there aren't among them.
pub(in crate::check) fn list(dir: &Path) -> io::Result<()> {
    let mut lines = String::new();
    for place in files_in(dir)? {
        let sum = Sha256::digest(&std::fs::read(dir.join(&place))?);
        lines.extend([&sum.to_hex(), GAP, &place, "\n"]);
    }
    std::fs::write(dir.join(LIST), lines)
}

fn files_in(dir: &Path) -> io::Result<BTreeSet<String>> {
    let mut files = BTreeSet::from([IN_CACHE, filed::LIST].map(String::from));
    for folder in (Cache { dir: PathBuf::new(), threads: 0 }).folders() {
        let entries = match std::fs::read_dir(dir.join(&folder)) {
            Err(error) if error.kind() == io::ErrorKind::NotFound => continue,
            entries => entries?,
        };
        let is_top = folder.as_os_str().is_empty();
        for entry in entries {
            let entry = entry?;
            let place = folder.join(entry.file_name());
            let is_antts = !is_top || place.extension().is_some_and(|it| it == "oantt");
            if is_antts && entry.file_type()?.is_file() {
                let place = place.to_str().filter(|it| !it.contains('\n'));
                files.insert(place.ok_or(io::ErrorKind::InvalidFilename)?.to_string());
            }
        }
    }
    Ok(files)
}

fn digest_from(hex: &str) -> Option<Digest> {
    let (pairs, []) = hex.as_bytes().as_chunks::<2>() else {
        return None;
    };
    let byte = |pair: &[u8; 2]| u8::from_str_radix(str::from_utf8(pair).ok()?, 16).ok();
    let bytes = pairs.iter().map(byte).collect::<Option<Vec<_>>>()?;
    let digest = Digest(bytes.try_into().ok()?);
    // `from_str_radix` takes a sign and capitals too.
    (digest.to_hex() == hex).then_some(digest)
}

#[cfg(test)]
mod tests {
    use std::sync::Arc;

    use antt_elab::artifact::resealed;

    use super::*;
    use crate::check::question::tests::Build;
    use crate::check::question::tests::IS_SMALL;

    /// The logic with a limit of 1, checked. That lists its files too.
    fn listed(test: &str) -> (Build, PathBuf) {
        let build = Build::new(test);
        build.set_limit(1);
        build.check_logic("checked");
        let checked = build.place("checked");
        (build, checked)
    }

    /// What a step over the checked folder gives by its list, or how it fails.
    fn by_list(build: &Build, own: &str, text: &str) -> Result<Vec<u8>, String> {
        let mut project = build.over("checked", text);
        for cache in &project.caches {
            project.hashed.caches.insert(cache.clone(), Arc::new(Folder::open(cache)?));
        }
        build.check(project, own)
    }

    fn change(file: &Path, change: impl FnOnce(String) -> String) {
        std::fs::write(file, change(std::fs::read_to_string(file).unwrap())).unwrap();
    }

    #[test]
    fn a_step_gives_the_same_over_a_folder_and_by_its_list() {
        let (build, checked) = listed("same");
        let of_folder = build.check(build.over("checked", IS_SMALL), "of-folder").unwrap();
        // The check of the logic gave antt the texts. By the list, it has to find each checked file.
        assert_eq!(by_list(&build, "by-list", IS_SMALL), Ok(of_folder.clone()));
        assert_eq!(build.files_in("of-folder"), build.files_in("by-list"));

        let lines = std::fs::read_to_string(checked.join(LIST)).unwrap();
        let places = Vec::from_iter(lines.lines().map(|it| it.split_once(GAP).unwrap().1));
        let some = ["Logic.oantt", "Logic.Limit.oantt", "carried/Logic.rests", "carried/sum", "link-records", "filed-modules"];
        assert!(some.iter().all(|it| places.contains(it)) && places.is_sorted(), "{places:?}");

        // The host's files are no concern of antt's, and what the list doesn't name isn't there for it.
        std::fs::write(checked.join("begun"), "now").unwrap();
        std::fs::write(checked.join("Logic.Stray.oantt"), "nothing that antt could read").unwrap();
        assert_eq!(by_list(&build, "stray", IS_SMALL), Ok(of_folder.clone()));
        change(&checked.join(LIST), |it| {
            String::from_iter(it.split_inclusive('\n').filter(|it| !it.ends_with("  Logic.Limit.oantt\n")))
        });
        assert_eq!(by_list(&build, "unlisted", IS_SMALL), Ok(of_folder));
        assert!(build.files_in("unlisted").contains_key(Path::new("Logic.Limit.oantt")));
        assert!(!build.files_in("by-list").contains_key(Path::new("Logic.Limit.oantt")));
    }

    /// The text says that the limit is 1. Another build's file says 2, and here it states the text of this one.
    #[test]
    fn a_file_whose_own_sums_are_right_is_refused_unless_it_is_the_listed_one() {
        let (build, checked) = listed("forged");
        build.set_limit(2);
        build.check_logic("other");
        build.set_limit(1);
        let read = |folder: &str| std::fs::read(build.place(folder).join("Logic.Limit.oantt")).unwrap();
        let source_in = |file: &[u8]| {
            let mut lines = file.split(|it| *it == b'\n');
            lines.find(|it| it.starts_with(b"--@ source ")).unwrap().to_vec()
        };
        let (own, other) = (read("checked"), read("other"));
        let (source, at) = (source_in(&own), source_in(&other));
        let at = other.windows(at.len()).position(|it| it == at).unwrap();
        let forged = [&other[..at], &source, &other[at + source.len()..]].concat();
        let forged = resealed(&forged).unwrap();

        let false_claim = IS_SMALL.replace("limit ≤ 1", "2 ≤ limit");
        assert!(by_list(&build, "false", &false_claim).unwrap_err().contains("omega"));
        for file in build.files_in("other").keys().filter(|it| it.starts_with("carried")) {
            std::fs::copy(build.place("other").join(file), checked.join(file)).unwrap();
        }
        std::fs::write(checked.join("Logic.Limit.oantt"), forged).unwrap();
        // antt itself has no way to tell.
        assert!(build.check(build.over("checked", &false_claim), "deceived").is_ok());
        let why = by_list(&build, "held", &false_claim).unwrap_err();
        assert!(why.contains(" isn't the file that ") && why.ends_with(&format!("{LIST} names")), "{why}");
    }

    #[test]
    fn a_missing_file_and_a_wrong_sum_fail_the_check() {
        let (build, checked) = listed("damaged");
        let file = checked.join("Logic.Limit.oantt");
        let expected = format!("{} isn't the file that {} names", file.display(), checked.join(LIST).display());
        let kept = std::fs::read(&file).unwrap();

        std::fs::remove_file(&file).unwrap();
        assert_eq!(by_list(&build, "missing", IS_SMALL), Err(expected.clone()));
        std::fs::write(&file, [&kept[..], b" "].concat()).unwrap();
        assert_eq!(by_list(&build, "longer", IS_SMALL), Err(expected.clone()));
        std::fs::write(&file, kept).unwrap();
        assert!(by_list(&build, "whole", IS_SMALL).is_ok());

        let sum_of_nothing = Sha256::digest(b"").to_hex();
        change(&checked.join(LIST), |it| {
            let line = it.lines().find(|it| it.ends_with("  Logic.Limit.oantt")).unwrap();
            it.replace(line, &format!("{sum_of_nothing}  Logic.Limit.oantt"))
        });
        assert_eq!(by_list(&build, "wrong-sum", IS_SMALL), Err(expected));
    }

    #[test]
    fn a_list_that_is_not_as_written_is_refused() {
        let build = Build::new("lists");
        let folder = build.place("checked");
        std::fs::create_dir_all(&folder).unwrap();
        assert!(Folder::open(&folder).unwrap_err().starts_with("files-by-sum: "));

        let sum = "0a".repeat(32);
        let line = |sum: &str, place: &str| format!("{sum}{GAP}{place}\n");
        let whole = line(&sum, "Logic.oantt") + &line(&sum, "carried/sum");
        let why = |list: &str| {
            std::fs::write(folder.join(LIST), list).unwrap();
            Folder::open(&folder).map(|it| it.files.len())
        };
        assert_eq!(why(&whole), Ok(2));
        assert_eq!(why(""), Ok(0));
        for sum in ["", &sum[1..], &sum[2..], &format!("{sum}00"), &sum.to_uppercase(), &sum.replace("0a", "+a"), &sum.replace("0a", "0g")] {
            assert!(why(&line(sum, "Logic.oantt")).unwrap_err().contains("has the line"), "{sum}");
        }
        assert!(why(&whole.replace("  ", " ")).unwrap_err().contains("has the line"));
        assert!(why(&whole.repeat(2)).unwrap_err().ends_with("has Logic.oantt twice"));
        assert!(why(&line(&sum, "carried/Logic.oantt")).unwrap_err().contains("has the part"));
    }
}
