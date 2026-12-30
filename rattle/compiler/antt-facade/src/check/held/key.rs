// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! What tells that a file of the library was replaced, moved, changed or added since a process read it.
//!
//! What the process holds isn't read again, so this is the only guard for it. It compares no bytes, but each file's inode, size
//! and times, and each link on the way to it.

use std::ffi::OsString;
use std::fs::Metadata;
use std::io::Error;
use std::os::unix::fs::MetadataExt;
use std::path::Component;
use std::path::Path;
use std::path::PathBuf;
use std::time::Duration;
use std::time::Instant;
use std::time::SystemTime;

/// Of each file, folder and link: device, inode, size, and the times of the last write and of the last change. Nobody can set the last.
type State = (PathBuf, [u64; 3], [(i64, i64); 2]);

/// The system's clock for files may stand still for so long, and a change within it wouldn't show.
const A_TICK: Duration = Duration::from_millis(50);

/// And so long where a file system knows only whole seconds, or pairs of them.
const A_COARSE_TICK: Duration = Duration::from_millis(2100);

/// Links nest at most this deep, or go in a circle.
const DEEPEST: usize = 64;

#[derive(Default)]
pub(super) struct Key {
    /// Each path as it was given, and what it led to.
    looked: Vec<(PathBuf, Vec<State>)>,
}

impl Key {
    /// Takes a file, or a folder with all below it. Call this before reading any of it.
    pub(super) fn add(&mut self, path: &Path) -> Result<(), String> {
        let cannot = |why: Error| format!("can't look at {}: {why}", path.display());
        let given = std::path::absolute(path).map_err(cannot)?;
        let began = Instant::now();
        loop {
            let states = states_of(&given).map_err(cannot)?;
            let now = SystemTime::now().duration_since(SystemTime::UNIX_EPOCH).unwrap_or_default();
            if states.iter().all(|it| is_settled(it.2[1], now)) {
                self.looked.push((given, states));
                return Ok(());
            }
            if began.elapsed() > 2 * A_COARSE_TICK {
                return Err(format!("{} is being changed, or has a time that is still to come", path.display()));
            }
            std::thread::sleep(A_TICK);
        }
    }

    /// The step folder beside the output would itself change a watched directory.
    /// Compare the directory itself, since the output may name it through a link.
    fn watches_parent(&self, output: &Path) -> Result<bool, String> {
        // Append before finding the parent, exactly as when creating the step folder.
        let next = super::folders::prefix(output);
        let parent = next.parent().ok_or_else(|| format!("no folder for {}", output.display()))?;
        let folder = if parent.as_os_str().is_empty() { Path::new(".") } else { parent };
        let it = folder.metadata().map_err(|why| format!("can't find the output folder {}: {why}", folder.display()))?;
        if !it.is_dir() {
            return Err(format!("{} isn't a folder", folder.display()));
        }
        Ok(self.watches(&it))
    }

    fn watches(&self, it: &Metadata) -> bool {
        self.looked.iter().any(|(_, states)| {
            states.iter().any(|(_, [device, inode, _], _)| (*device, *inode) == (it.dev(), it.ino()))
        })
    }

    /// A watched file may be implicit, such as the list beside a crate's contracts.
    pub(super) fn check_output(&self, output: &str) -> Result<(), String> {
        if self.watches_parent(output.as_ref())? {
            return Err(format!("give an output outside the library folders in place of {output}"));
        }
        for ending in ["", ".axioms", ".left_out", ".cache"] {
            let path = super::folders::beside(output.as_ref(), ending);
            match path.metadata() {
                Ok(it) if self.watches(&it) => return Err(format!("writing {} would overwrite an input", path.display())),
                Err(why) if why.kind() != std::io::ErrorKind::NotFound => {
                    return Err(format!("can't check {}: {why}", path.display()));
                }
                _ => {}
            }
        }
        Ok(())
    }

    /// Fails if anything there isn't as it was.
    pub(super) fn look(&self) -> Result<(), String> {
        for (path, before) in &self.looked {
            let now = states_of(path).map_err(|why| format!("can't look at {} any more: {why}", path.display()))?;
            if now == *before {
                continue;
            }
            let other = before.iter().find(|it| !now.contains(it)).or(now.iter().find(|it| !before.contains(it)));
            let what = other.map_or(path, |it| &it.0).display();
            return Err(format!("{what} has changed since this process read the library"));
        }
        Ok(())
    }

    pub(super) fn count(&self) -> usize {
        self.looked.iter().map(|it| it.1.len()).sum()
    }
}

/// All that a path leads to, in the order of the paths: the links on the way, the file or folder, and all below that. A link below
/// is followed in the same way, so one that leads elsewhere shows, and one that did so for a while.
fn states_of(path: &Path) -> std::io::Result<Vec<State>> {
    let mut all = Vec::new();
    let mut open = vec![(real_path_of(path, &mut all)?, 0)];
    while let Some((path, depth)) = open.pop() {
        let it = path.metadata()?;
        if it.is_dir() {
            if depth == DEEPEST {
                return Err(Error::other(format!("{} is nested too deep", path.display())));
            }
            for entry in path.read_dir()? {
                let entry = entry?;
                if entry.file_type()?.is_symlink() {
                    real_path_of(&entry.path(), &mut all)?;
                }
                open.push((entry.path(), depth + 1));
            }
        }
        all.push(state_of(path, &it));
    }
    all.sort_unstable();
    Ok(all)
}

/// Whether another change now would get another time than this last one.
fn is_settled((seconds, nanoseconds): (i64, i64), now: Duration) -> bool {
    let since = now.checked_sub(Duration::new(seconds.max(0).cast_unsigned(), nanoseconds as u32));
    let tick = if nanoseconds == 0 { A_COARSE_TICK } else { A_TICK };
    since.is_some_and(|it| it > tick)
}

fn state_of(path: PathBuf, it: &Metadata) -> State {
    let times = [(it.mtime(), it.mtime_nsec()), (it.ctime(), it.ctime_nsec())];
    (path, [it.dev(), it.ino(), it.size()], times)
}

/// Where an absolute path leads. Each link on the way goes to `links`.
fn real_path_of(path: &Path, links: &mut Vec<State>) -> std::io::Result<PathBuf> {
    let parts = |path: &Path| -> Vec<OsString> {
        let named = path.components().filter(|it| matches!(it, Component::Normal(_) | Component::ParentDir));
        named.rev().map(|it| it.as_os_str().to_owned()).collect()
    };
    let (mut left, mut here, mut count) = (parts(path), PathBuf::from("/"), 0);
    while let Some(part) = left.pop() {
        if part == ".." {
            here.pop();
            continue;
        }
        let next = here.join(part);
        let it = next.symlink_metadata()?;
        if !it.is_symlink() {
            here = next;
            continue;
        }
        count += 1;
        if count > DEEPEST {
            return Err(Error::other(format!("{} has too many links", path.display())));
        }
        let to = next.read_link()?;
        links.push(state_of(next, &it));
        if to.is_absolute() {
            here = PathBuf::from("/");
        }
        left.extend(parts(&to));
    }
    Ok(here)
}

#[cfg(test)]
mod tests {
    use std::os::unix::fs::symlink;

    use super::*;

    /// What a look says after `change`, in a folder with `one` and `below/two`.
    fn after(name: &str, change: impl FnOnce(&Path)) -> Result<(), String> {
        let place = std::env::temp_dir().canonicalize().unwrap();
        let folder = place.join(format!("antt-key-{}-{name}", std::process::id()));
        std::fs::create_dir_all(folder.join("below")).unwrap();
        std::fs::write(folder.join("one"), "1").unwrap();
        std::fs::write(folder.join("below/two"), "2").unwrap();
        let mut key = Key::default();
        key.add(&folder).unwrap();
        assert_eq!((key.count(), key.look()), (4, Ok(())));
        change(&folder);
        let said = key.look();
        std::fs::remove_dir_all(folder).unwrap();
        said
    }

    /// What a look says of `given`, after `change` in a folder where `now` leads to `old`, `given/file` to `now/file`, and `new`
    /// has the same as `old`.
    fn after_links(name: &str, given: &str, change: impl FnOnce(&Path)) -> Result<(), String> {
        let folder = std::env::temp_dir().join(format!("antt-links-{}-{name}", std::process::id()));
        for it in ["old", "new", "given"] {
            std::fs::create_dir_all(folder.join(it)).unwrap();
        }
        for it in ["old", "new"] {
            std::fs::write(folder.join(it).join("file"), "1").unwrap();
        }
        symlink("old", folder.join("now")).unwrap();
        symlink("../now/file", folder.join("given/file")).unwrap();
        let mut key = Key::default();
        key.add(&folder.join(given)).unwrap();
        assert_eq!(key.look(), Ok(()));
        change(&folder);
        let said = key.look();
        std::fs::remove_dir_all(folder).unwrap();
        said
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn an_executable_and_its_printed_name_can_be_different_files() {
        use std::os::unix::ffi::OsStrExt;

        let folder = std::env::temp_dir().join(format!("antt-binary-{}", std::process::id()));
        std::fs::create_dir(&folder).unwrap();
        let binary = folder.join(std::ffi::OsStr::from_bytes(b"rattle-\xff"));
        let printed = folder.join("rattle-\u{fffd}");
        std::fs::write(&binary, "first").unwrap();
        std::fs::write(&printed, "other").unwrap();
        let mut key = Key::default();
        key.add(&binary).unwrap();
        std::fs::remove_file(&printed).unwrap();
        assert_eq!(key.look(), Ok(()));
        std::fs::remove_file(&binary).unwrap();
        assert!(key.look().is_err());
        std::fs::remove_dir(folder).unwrap();
    }

    #[test]
    fn the_output_must_be_outside_the_library_even_through_a_link() {
        let folder = std::env::temp_dir().join(format!("antt-output-{}", std::process::id()));
        std::fs::create_dir_all(folder.join("logic/part")).unwrap();
        symlink("logic/part", folder.join("other")).unwrap();
        let mut key = Key::default();
        key.add(&folder.join("logic")).unwrap();
        assert!(!key.watches_parent(&folder.join("out")).unwrap());
        assert!(key.watches_parent(&folder.join("absent/out")).is_err());
        for output in ["logic/out", "logic/part/out", "other/out", "logic/", "logic/part///", "other/"] {
            assert!(key.watches_parent(&folder.join(output)).unwrap());
        }
        std::fs::remove_dir_all(folder).unwrap();
    }

    #[test]
    fn check_the_longest_list_name_before_clearing_the_output() {
        let folder = std::env::temp_dir().join(format!("antt-long-{}", std::process::id()));
        std::fs::create_dir(&folder).unwrap();
        let key = Key::default();
        let fits = folder.join("a".repeat(246));
        let too_long = folder.join("a".repeat(247));
        std::fs::write(&too_long, "previous").unwrap();
        key.check_output(fits.to_str().unwrap()).unwrap();
        assert!(key.check_output(too_long.to_str().unwrap()).unwrap_err().contains(".left_out"));
        std::fs::remove_dir_all(folder).unwrap();
    }

    #[test]
    fn a_list_beside_the_result_can_also_name_a_watched_file() {
        let folder = std::env::temp_dir().join(format!("antt-lists-{}", std::process::id()));
        std::fs::create_dir(&folder).unwrap();
        let list = folder.join("contracts.below");
        std::fs::write(&list, "original").unwrap();
        let mut key = Key::default();
        key.add(&list).unwrap();
        assert!(key.check_output(list.to_str().unwrap()).is_err());
        let output = folder.join("result");
        let name = output.to_str().unwrap();
        for suffix in [".axioms", ".left_out", ".cache"] {
            let alias = crate::check::held::folders::beside(&output, suffix);
            std::fs::hard_link(&list, &alias).unwrap();
            assert!(key.check_output(name).is_err());
            std::fs::remove_file(alias).unwrap();
        }
        assert_eq!(key.check_output(name), Ok(()));
        std::fs::remove_dir_all(folder).unwrap();
    }

    #[test]
    fn each_time_has_to_be_older_than_its_own_tick() {
        let now = Duration::new(100, 0);
        let settled = [(99, 940_000_000), (97, 0)];
        let open = [(99, 960_000_000), (98, 0), (100, 0), (101, 5)];
        assert!(settled.iter().all(|it| is_settled(*it, now)));
        assert!(!open.iter().any(|it| is_settled(*it, now)));
    }

    /// A link gets another in its place.
    fn switch(link: PathBuf, to: &str) {
        let new = link.with_extension("new");
        symlink(to, &new).unwrap();
        std::fs::rename(new, link).unwrap();
    }

    #[test]
    fn each_link_that_leads_elsewhere_shows() {
        let mut shown = Vec::new();
        // The given path is a link, there is one above it, and one is in the given folder.
        for given in ["given/file", "now/file", "given"] {
            let name = given.replace('/', "-");
            shown.push(after_links(&format!("{name}-switched"), given, |it| switch(it.join("now"), "new")));
            shown.push(after_links(&format!("{name}-back"), given, |it| {
                switch(it.join("now"), "new");
                switch(it.join("now"), "old");
            }));
        }
        let own = |it: &Path| switch(it.join("given/file"), "../new/file");
        shown.push(after_links("own", "given/file", own));
        assert!(shown.iter().all(|it| it.as_ref().is_err_and(|it| it.contains("has changed"))), "{shown:?}");
        assert_eq!(after_links("beside", "now/file", own), Ok(()));
    }

    #[test]
    fn each_change_of_the_library_shows() {
        let write = |to: PathBuf, text| std::fs::write(to, text).unwrap();
        let shown = [
            after("same-length", |it| write(it.join("below/two"), "3")),
            // As it was, but for the time that nobody can set.
            after("back", |it| {
                let two = it.join("below/two");
                let was = two.metadata().unwrap().modified().unwrap();
                write(two.clone(), "3");
                write(two.clone(), "2");
                std::fs::File::options().write(true).open(two).unwrap().set_modified(was).unwrap();
            }),
            after("added", |it| write(it.join("below/three"), "3")),
            after("removed", |it| std::fs::remove_file(it.join("one")).unwrap()),
            after("replaced", |it| {
                write(it.join("new"), "1");
                std::fs::rename(it.join("new"), it.join("one")).unwrap();
            }),
            after("moved", |it| std::fs::rename(it.join("below"), it.join("beside")).unwrap()),
        ];
        assert!(shown.iter().all(|it| it.as_ref().is_err_and(|it| it.contains("has changed"))), "{shown:?}");
        assert_eq!(after("read", |it| _ = std::fs::read(it.join("one")).unwrap()), Ok(()));
    }
}
