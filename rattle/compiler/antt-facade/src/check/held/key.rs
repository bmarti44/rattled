// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! What tells that a file of the library was replaced, moved, changed or added since a process read it.
//!
//! What the process holds isn't read again, so this is the only guard for it.

use std::io::Error;
use std::os::unix::fs::MetadataExt;
use std::path::Path;
use std::path::PathBuf;
use std::time::Duration;
use std::time::Instant;
use std::time::SystemTime;

/// Of each file and folder: device, inode, size, and the times of the last write and of the last change. Nobody can set the last.
type State = (PathBuf, [u64; 3], [(i64, i64); 2]);

/// The system's clock for files may stand still for so long, and a change within it wouldn't show.
const A_TICK: Duration = Duration::from_millis(50);

/// Links nest at most this deep, or go in a circle.
const DEEPEST: usize = 64;

#[derive(Default)]
pub(super) struct Key {
    looked: Vec<(PathBuf, Vec<State>)>,
}

impl Key {
    /// Takes a file, or a folder with all below it. Call this before reading any of it.
    pub(super) fn add(&mut self, path: &str) -> Result<(), String> {
        let cannot = |why: Error| format!("can't look at {path}: {why}");
        let real = Path::new(path).canonicalize().map_err(cannot)?;
        let began = Instant::now();
        loop {
            let states = states_of(&real).map_err(cannot)?;
            let newest = states.iter().map(|it| it.2[1]).max().unwrap_or_default();
            let now = SystemTime::now().duration_since(SystemTime::UNIX_EPOCH).unwrap_or_default();
            let since = now.checked_sub(Duration::new(newest.0.max(0).cast_unsigned(), newest.1 as u32));
            if since.is_some_and(|it| it > A_TICK) {
                self.looked.push((real, states));
                return Ok(());
            }
            if began.elapsed() > 40 * A_TICK {
                return Err(format!("{path} is being changed, or has a time that is still to come"));
            }
            std::thread::sleep(A_TICK);
        }
    }

    /// Fails if anything there isn't as it was.
    pub(super) fn look(&self) -> Result<(), String> {
        if crate::trial_is_set("TRIAL_NO_KEY") {
            return Ok(());
        }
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

/// In the order of their paths. Links are followed, so one that leads elsewhere shows.
fn states_of(path: &Path) -> std::io::Result<Vec<State>> {
    let (mut all, mut open) = (Vec::new(), vec![(path.to_path_buf(), 0)]);
    while let Some((path, depth)) = open.pop() {
        let it = path.metadata()?;
        if it.is_dir() {
            if depth == DEEPEST {
                return Err(Error::other(format!("{} is nested too deep", path.display())));
            }
            for entry in path.read_dir()? {
                open.push((entry?.path(), depth + 1));
            }
        }
        all.push((
            path,
            [it.dev(), it.ino(), it.size()],
            [(it.mtime(), it.mtime_nsec()), (it.ctime(), it.ctime_nsec())],
        ));
    }
    all.sort_unstable();
    Ok(all)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// What a look says after `change`, in a folder with `one` and `below/two`.
    fn after(name: &str, change: impl FnOnce(&Path)) -> Result<(), String> {
        let folder = std::env::temp_dir().join(format!("antt-key-{}-{name}", std::process::id()));
        std::fs::create_dir_all(folder.join("below")).unwrap();
        std::fs::write(folder.join("one"), "1").unwrap();
        std::fs::write(folder.join("below/two"), "2").unwrap();
        let mut key = Key::default();
        key.add(folder.to_str().unwrap()).unwrap();
        assert_eq!((key.count(), key.look()), (4, Ok(())));
        change(&folder);
        let said = key.look();
        std::fs::remove_dir_all(folder).unwrap();
        said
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
