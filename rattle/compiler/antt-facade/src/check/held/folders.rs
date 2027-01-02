// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Where a copy writes. Only the process that made it puts anything in the place where a result is expected.

use std::fs::DirBuilder;
use std::fs::File;
use std::hash::BuildHasher;
use std::hash::BuildHasherDefault;
use std::hash::DefaultHasher;
use std::hash::RandomState;
use std::io::Error;
use std::io::ErrorKind;
use std::io::Result;
use std::io::Write;
use std::os::unix::fs::DirBuilderExt;
use std::os::unix::fs::MetadataExt;
use std::path::Path;
use std::path::PathBuf;

/// A step's output has this name in its folder, and antt's files have `CACHE`.
const OUTPUT: &str = "output";
const CACHE: &str = "output.cache";
const OWNER: &str = ".rattled-session";
const LIST: &str = ".rattled-files";

/// A folder of this process alone, beside its output. It holds one for each step, and the files of the last one that passed.
pub(super) struct Folders {
    owner: u32,
    relative_to: Option<PathBuf>,
    own: PathBuf,
    output: PathBuf,
    writes_output: bool,
    /// Antt's files of the last step that passed. Nobody else can change them.
    kept: PathBuf,
}

/// Append to the path as given, even for a trailing slash.
pub(super) fn beside(output: &Path, more: &str) -> PathBuf {
    let mut name = output.as_os_str().to_owned();
    name.push(more);
    name.into()
}

/// Leave room in a 255-byte name for a ten-digit process number, a dash and sixteen random digits.
/// Cleanup looks for the same prefix and checks the marker inside each folder.
pub(super) fn prefix(output: &Path) -> PathBuf {
    let mut prefix = beside(output, ".session-");
    if let Some(name) = prefix.file_name()
        && name.len() > 255 - 27
    {
        let short = BuildHasherDefault::<DefaultHasher>::default().hash_one(name);
        prefix.set_file_name(format!(".{short:016x}.session-"));
    }
    prefix
}

/// Check the absolute paths before the host clears an old theorem. A step receives its folder as a string.
/// A replacement character would name a different cache from the one the host checks.
pub(super) fn paths(output: &Path) -> Result<(Option<PathBuf>, PathBuf)> {
    let base = if output.is_absolute() { None } else { Some(std::env::current_dir()?) };
    if base.as_ref().is_some_and(|it| it.to_str().is_none()) {
        return Err(Error::other("the working directory is not UTF-8. Give an absolute output name"));
    }
    let process = std::process::id();
    let own = beside(&prefix(output), &format!("{process}-{:016x}", RandomState::new().hash_one(process)));
    // Cleanup must still find this folder if the host changes its working directory.
    let own = if let Some(base) = &base { base.join(own) } else { own };
    // Ask about the list both before and after the cache moves. A long basename is shortened only in the private folder.
    let private = own.join(format!("step-{}", super::MOST_STEPS)).join(CACHE);
    for (what, folder) in [("session folder", private), ("published cache", beside(output, ".cache"))] {
        folder
            .join(LIST)
            .try_exists()
            .map_err(|why| Error::new(why.kind(), format!("can't check the {what} at {}: {why}", folder.display())))?;
    }
    Ok((base, own))
}

impl Folders {
    /// Only the output the host cleared for this step can receive the result.
    pub(super) fn matches(&self, output: &str, writes_output: bool) -> bool {
        self.output.as_os_str() == std::ffi::OsStr::new(output)
            && self.writes_output == writes_output
            && self.relative_to.as_ref().is_none_or(|base| std::env::current_dir().is_ok_and(|here| here == *base))
    }

    /// Nobody can guess its name, and nobody else may enter. If the name is taken, that is an error.
    pub(super) fn beside(output: &str, writes_output: bool) -> Result<Folders> {
        let output = PathBuf::from(output);
        let (relative_to, own) = paths(&output)?;
        remove_those_of_ended_processes(&output);
        let process = std::process::id();
        DirBuilder::new().mode(0o700).create(&own)?;
        let name = own.file_name().ok_or(ErrorKind::InvalidInput)?;
        std::fs::write(own.join(OWNER), name.as_encoded_bytes()).inspect_err(|_| {
            _ = std::fs::remove_dir(&own);
        })?;
        Ok(Folders { owner: process, relative_to, kept: own.join("kept"), own, output, writes_output })
    }

    /// For what antt may write while it loads.
    pub(super) fn for_loading(&self) -> Result<PathBuf> {
        let folder = self.own.join("loading");
        DirBuilder::new().create(&folder)?;
        Ok(folder)
    }

    /// A new one, which is empty.
    pub(super) fn for_step(&self, number: usize) -> Result<PathBuf> {
        let folder = self.own.join(format!("step-{number}"));
        DirBuilder::new().create(&folder)?;
        Ok(folder)
    }

    /// Gives a step antt's files of the last one that passed, if there was one. The step's copy does so for itself.
    pub(super) fn begin(&self, step: &Path) -> Result<()> {
        match self.kept.is_dir() {
            true => copy_all(&self.kept, &step.join(CACHE)),
            false => Ok(()),
        }
    }

    fn cache(&self) -> PathBuf {
        beside(&self.output, ".cache")
    }

    /// The host checked the output against the inputs and removed it. Anything that has
    /// appeared since belongs to another writer. We are responsible only for our cache.
    pub(super) fn clear(&self) -> Result<()> {
        match self.output.symlink_metadata() {
            Err(why) if why.kind() == ErrorKind::NotFound => {}
            Err(why) => return Err(why),
            Ok(_) => return Err(Error::other("another file appeared at the output")),
        }
        remove_cache(&self.cache())
    }

    /// After a step that has passed. If this fails, nothing of the result is left there. It gives what [`super::Stepped::file`]
    /// says, as read while nobody else could reach the file.
    pub(super) fn put_in_place(&self, step: &Path) -> Result<String> {
        let (output, cache) = (step.join(OUTPUT), step.join(CACHE));
        let has_output = self.writes_output || output.try_exists()?;
        let mut file = String::new();
        if has_output {
            let it = output.symlink_metadata()?;
            if !it.is_file() {
                return Err(Error::other("the output of a passing step is not a file"));
            }
            file = format!("{} {} {} {} {}", it.dev(), it.ino(), it.size(), it.mtime(), it.mtime_nsec());
        }
        let has_cache = cache.try_exists()?;
        if has_cache {
            if self.cache().try_exists()? {
                return Err(Error::other("another cache appeared during the step"));
            }
            // Check the kind of every entry before reading any of them as a file.
            let (list, files) = contents(&cache)?;
            // The contents are known only now. A rename can succeed even if a name inside would be too long to read.
            if let Some(longest) = files.iter().max_by_key(|path| path.as_os_str().len()) {
                let destination = self.cache().join(longest.strip_prefix(&cache).map_err(Error::other)?);
                destination.try_exists().map_err(|why| {
                    Error::new(why.kind(), format!("can't check the published cache file at {}: {why}", destination.display()))
                })?;
            }
            if has_one_attempt(&cache)? {
                let new = step.join("kept");
                copy_all(&cache, &new)?;
                if_there(std::fs::rename(&self.kept, step.join("old")))?;
                std::fs::rename(new, &self.kept)?;
            }
            // Only a complete, unchanged cache of ours can be removed on the next request.
            File::create_new(cache.join(LIST))?.write_all(&list)?;
            std::fs::rename(cache, self.cache())?;
        }
        // The result comes last. A concurrent writer wins and the session ends, including its private copy.
        if has_output {
            std::fs::hard_link(output, &self.output).inspect_err(|_| {
                if has_cache {
                    _ = remove_cache(&self.cache());
                }
            })?;
        }
        Ok(file)
    }
}

impl Drop for Folders {
    fn drop(&mut self) {
        if std::process::id() == self.owner {
            _ = std::fs::remove_dir_all(&self.own);
        }
    }
}

/// List the files while the cache is still private. A rename preserves its device and inode.
/// Never follow links or interpret names read from a list as paths to remove.
fn contents(cache: &Path) -> Result<(Vec<u8>, Vec<PathBuf>)> {
    let root = cache.symlink_metadata()?;
    if !root.is_dir() {
        return Err(ErrorKind::NotADirectory.into());
    }
    let mut list = Vec::new();
    writeln!(list, "Rattled {} {}", root.dev(), root.ino())?;
    let mut paths = Vec::new();
    let mut open = vec![cache.to_path_buf()];
    let marker = cache.join(LIST);
    while let Some(folder) = open.pop() {
        for entry in folder.read_dir()? {
            let entry = entry?;
            let path = entry.path();
            if path == marker {
                continue;
            }
            let kind = entry.file_type()?;
            if kind.is_dir() {
                open.push(path.clone());
            } else if !kind.is_file() {
                return Err(Error::other(format!("unexpected file at {}", path.display())));
            }
            paths.push(path);
        }
    }
    paths.sort_unstable();
    for path in &paths {
        let it = path.symlink_metadata()?;
        let name = path.strip_prefix(cache).map_err(Error::other)?;
        let times = (it.mtime(), it.mtime_nsec(), it.ctime(), it.ctime_nsec());
        writeln!(list, "{name:?} {} {} {} {times:?}", it.dev(), it.ino(), it.size())?;
    }
    Ok((list, paths))
}

fn remove_cache(cache: &Path) -> Result<()> {
    let leave = || Error::other(format!("{} is not an unchanged cache of this command", cache.display()));
    match cache.symlink_metadata() {
        Err(why) if why.kind() == ErrorKind::NotFound => return Ok(()),
        Err(why) => return Err(why),
        Ok(it) if !it.is_dir() => return Err(leave()),
        Ok(_) => {}
    }
    let marker = cache.join(LIST);
    if !marker.symlink_metadata().is_ok_and(|it| it.is_file()) {
        return Err(leave());
    }
    let (list, paths) = contents(cache)?;
    if marker.metadata()?.len() != list.len() as u64 || std::fs::read(&marker)? != list {
        return Err(leave());
    }
    // Remove only those paths, children before parents. A new file keeps its folder.
    for path in paths.into_iter().rev() {
        if path.symlink_metadata()?.is_dir() {
            std::fs::remove_dir(path)?;
        } else {
            std::fs::remove_file(path)?;
        }
    }
    std::fs::remove_file(marker)?;
    std::fs::remove_dir(cache)
}

/// After a second attempt, antt's files are of two sets of libraries (AnTT-C106), so no later step may begin with them.
fn has_one_attempt(cache: &Path) -> Result<bool> {
    for entry in cache.read_dir()? {
        if entry?.file_name().as_encoded_bytes().starts_with(b"run-") {
            return Ok(false);
        }
    }
    Ok(true)
}

fn if_there(done: Result<()>) -> Result<()> {
    match done {
        Err(why) if why.kind() == ErrorKind::NotFound => Ok(()),
        done => done,
    }
}

/// A new folder with copies of all files in another one.
fn copy_all(from: &Path, to: &Path) -> Result<()> {
    let mut open = vec![(from.to_path_buf(), to.to_path_buf())];
    while let Some((from, to)) = open.pop() {
        let entries = from.read_dir()?;
        DirBuilder::new().create(&to)?;
        for entry in entries {
            let entry = entry?;
            let place = to.join(entry.file_name());
            if entry.file_type()?.is_dir() {
                open.push((entry.path(), place));
            } else {
                std::fs::copy(entry.path(), place)?;
            }
        }
    }
    Ok(())
}

/// A process that was killed leaves its folder.
///
/// Two containers that share the folder don't see each other's processes. Then one takes the other's away, whose next step fails
/// for it.
fn remove_those_of_ended_processes(output: &Path) {
    if !Path::new("/proc/self").exists() {
        return;
    }
    let begins = prefix(output);
    let (Some(folder), Some(begins)) = (begins.parent(), begins.file_name().and_then(|it| it.to_str())) else {
        return;
    };
    let folder = if folder.as_os_str().is_empty() { Path::new(".") } else { folder };
    for entry in folder.read_dir().into_iter().flatten().flatten() {
        let name = entry.file_name();
        let Some((pid, suffix)) = name.to_str().and_then(|it| it.strip_prefix(begins)?.split_once('-')) else {
            continue;
        };
        let marker = entry.path().join(OWNER);
        if !pid.starts_with('0')
            && pid.bytes().all(|it| it.is_ascii_digit())
            && pid.parse::<u32>().is_ok()
            && suffix.len() == 16
            && suffix.bytes().all(|it| it.is_ascii_hexdigit() && !it.is_ascii_uppercase())
            && matches!(Path::new(&format!("/proc/{pid}")).try_exists(), Ok(false))
            && entry.file_type().is_ok_and(|it| it.is_dir())
            && marker.symlink_metadata().is_ok_and(|it| it.is_file() && it.len() == name.len() as u64)
            && std::fs::read(marker).is_ok_and(|it| it == name.as_encoded_bytes())
        {
            _ = std::fs::remove_dir_all(entry.path());
        }
    }
}

#[cfg(test)]
mod tests {
    use std::fs;

    use super::*;

    const LIMIT: usize = if cfg!(target_os = "macos") { 1024 } else { 4096 };

    #[test]
    fn the_session_folder_can_be_too_far_down_even_when_the_lists_fit() {
        // A short name can fit even with the session suffix, yet leave too little room for step-500's list.
        // With a long name only the list in the published cache is too far down.
        for (length, left) in [(3, 52), (240, 17)] {
            let lead = "./".repeat((LIMIT - left - length) / 2);
            let output = PathBuf::from(format!("/{lead}{}", "a".repeat(length)));
            assert!(beside(&output, ".left_out").try_exists().is_ok());
            assert_eq!(paths(&output).unwrap_err().kind(), ErrorKind::InvalidFilename);
        }
        let base = std::env::current_dir().unwrap();
        let extra = LIMIT.saturating_sub(base.as_os_str().len() + 55);
        let relative = PathBuf::from(format!("{}out", "./".repeat(extra / 2)));
        assert_eq!(paths(&relative).unwrap_err().kind(), ErrorKind::InvalidFilename);
    }

    #[test]
    fn a_published_cache_must_still_have_room_for_each_file() {
        let root = std::env::temp_dir().join(format!("held-{:016x}", RandomState::new().hash_one(std::process::id())));
        let extra = LIMIT.checked_sub(root.as_os_str().len() + 240 + 32).expect("need a shorter temporary directory");
        let lead = "./".repeat(extra / 2);
        fs::create_dir(&root).unwrap();
        let output = root.join(format!("{lead}{}", "a".repeat(240)));
        let folders = Folders::beside(output.to_str().unwrap(), true).unwrap();
        let step = folders.for_step(1).unwrap();
        fs::write(step.join(OUTPUT), "passed").unwrap();
        fs::create_dir(step.join(CACHE)).unwrap();
        fs::write(step.join(CACHE).join("x".repeat(64)), "entry").unwrap();
        let error = folders.put_in_place(&step).unwrap_err();
        assert_eq!(error.kind(), ErrorKind::InvalidFilename);
        assert!(error.to_string().contains(&folders.cache().join("x".repeat(64)).display().to_string()));
        assert!(!output.try_exists().unwrap());
        assert!(!folders.cache().try_exists().unwrap());
        drop(folders);
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn it_says_which_file_it_named_even_if_another_has_that_name_by_now() {
        let root = std::env::temp_dir().join(format!("held-{:016x}", RandomState::new().hash_one(std::process::id())));
        fs::create_dir(&root).unwrap();
        let (output, newer) = (root.join("app.theorem"), root.join("newer"));
        let folders = Folders::beside(output.to_str().unwrap(), true).unwrap();
        let step = folders.for_step(1).unwrap();
        fs::write(step.join(OUTPUT), "passed").unwrap();
        let said = folders.put_in_place(&step).unwrap();
        let words = |path: &Path| {
            let it = path.symlink_metadata().unwrap();
            format!("{} {} {} {} {}", it.dev(), it.ino(), it.size(), it.mtime(), it.mtime_nsec())
        };
        // The host asks once the step's folder is gone, and with it the other link.
        fs::remove_dir_all(&step).unwrap();
        assert_eq!(said, words(&output));
        fs::write(&newer, "passed").unwrap();
        fs::rename(&newer, &output).unwrap();
        assert_ne!(said, words(&output));

        // A trial that writes nothing names nothing.
        fs::remove_file(&output).unwrap();
        drop(folders);
        let folders = Folders::beside(output.to_str().unwrap(), false).unwrap();
        let step = folders.for_step(1).unwrap();
        assert_eq!(folders.put_in_place(&step).unwrap(), "");
        drop(folders);
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn a_long_output_leaves_room_for_the_sessions_folder() {
        let root = std::env::temp_dir().join(format!("held-{:016x}", RandomState::new().hash_one(std::process::id())));
        fs::create_dir(&root).unwrap();
        let output = root.join(format!("{}.theorem", "a".repeat(232)));
        let folders = Folders::beside(output.to_str().unwrap(), true).unwrap();
        let step = folders.for_step(1).unwrap();
        fs::write(step.join(OUTPUT), "passed").unwrap();
        fs::create_dir(step.join(CACHE)).unwrap();
        folders.put_in_place(&step).unwrap();
        assert_eq!(fs::read_to_string(&output).unwrap(), "passed");
        drop(folders);
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn only_the_sessions_own_files_go_away() {
        let root = std::env::temp_dir().join(format!("held-{:016x}", RandomState::new().hash_one(std::process::id())));
        fs::create_dir(&root).unwrap();
        let output = root.join("app");
        let cache = root.join("app.cache");
        let neighbors = ["app.session-20261229-notes", "app.session-4294967295-deadbeef00000000", "app.cache"];
        for name in neighbors {
            let path = root.join(name);
            fs::create_dir(&path).unwrap();
            fs::write(path.join("source"), "kept").unwrap();
        }
        let folders = Folders::beside(output.to_str().unwrap(), true).unwrap();
        assert!(folders.clear().is_err());
        for name in neighbors {
            assert_eq!(fs::read_to_string(root.join(name).join("source")).unwrap(), "kept");
        }
        fs::remove_dir_all(&cache).unwrap();

        let step = folders.for_step(1).unwrap();
        fs::create_dir(step.join(CACHE)).unwrap();
        fs::write(step.join(CACHE).join("entry"), "ready").unwrap();
        assert!(folders.put_in_place(&step).is_err());
        assert!(!cache.exists());
        fs::write(step.join(OUTPUT), "passed").unwrap();
        fs::write(&output, "another writer").unwrap();
        assert!(folders.clear().is_err());
        assert_eq!(fs::read_to_string(&output).unwrap(), "another writer");
        assert!(folders.put_in_place(&step).is_err());
        assert_eq!(fs::read_to_string(&output).unwrap(), "another writer");
        assert!(!cache.exists());

        fs::remove_file(&output).unwrap();
        let step = folders.for_step(2).unwrap();
        fs::write(step.join(OUTPUT), "passed").unwrap();
        fs::create_dir(step.join(CACHE)).unwrap();
        fs::write(step.join(CACHE).join("entry"), "ready").unwrap();
        folders.put_in_place(&step).unwrap();
        fs::remove_file(&output).unwrap();
        fs::write(cache.join("source"), "kept").unwrap();
        assert!(folders.clear().is_err());
        assert_eq!(fs::read_to_string(cache.join("source")).unwrap(), "kept");
        fs::remove_file(cache.join("source")).unwrap();
        folders.clear().unwrap();
        assert!(!cache.exists());
        let private = folders.own.clone();
        drop(folders);
        assert!(!private.exists());
        fs::remove_dir_all(&root).unwrap();
    }
}
