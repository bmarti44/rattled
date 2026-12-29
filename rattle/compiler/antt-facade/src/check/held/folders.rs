// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Where a copy writes. Only the process that made it puts anything in the place where a result is expected.

use std::fs::DirBuilder;
use std::hash::BuildHasher;
use std::hash::RandomState;
use std::io::ErrorKind;
use std::io::Result;
use std::os::unix::fs::DirBuilderExt;
use std::path::Path;
use std::path::PathBuf;

/// A step's output has this name in its folder, and antt's files have `CACHE`.
const OUTPUT: &str = "output";
const CACHE: &str = "output.cache";

/// A folder of this process alone, beside its output. It holds one for each step, and the files of the last one that passed.
#[derive(Clone)]
pub(super) struct Folders {
    own: PathBuf,
    output: PathBuf,
    /// Antt's files of the last step that passed. Nobody else can change them.
    kept: PathBuf,
}

/// `PATH.session-PROCESS-` begins the name.
fn beside(output: &Path, more: &str) -> PathBuf {
    let mut name = output.as_os_str().to_owned();
    name.push(more);
    name.into()
}

impl Folders {
    /// Nobody can guess its name, and nobody else may enter. If the name is taken, that is an error.
    pub(super) fn beside(output: &str) -> Result<Folders> {
        let output = PathBuf::from(output);
        remove_those_of_ended_processes(&output);
        let process = std::process::id();
        let own = beside(&output, &format!(".session-{process}-{:016x}", RandomState::new().hash_one(process)));
        DirBuilder::new().mode(0o700).create(&own)?;
        Ok(Folders { kept: own.join("kept"), own, output })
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

    /// Before a step, so that nothing old stands where its result is expected.
    pub(super) fn clear(&self) -> Result<()> {
        if_there(std::fs::remove_file(&self.output))?;
        if_there(std::fs::remove_dir_all(self.cache()))
    }

    /// After a step that has passed. If this fails, nothing of the result is left there.
    pub(super) fn put_in_place(&self, step: &Path) -> Result<()> {
        self.puts_in_place(step).inspect_err(|_| {
            _ = self.clear();
        })
    }

    /// Each folder gets its name once it is whole, and the output comes last.
    fn puts_in_place(&self, step: &Path) -> Result<()> {
        let (output, cache) = (step.join(OUTPUT), step.join(CACHE));
        if cache.is_dir() {
            if has_one_attempt(&cache)? {
                let new = step.join("kept");
                copy_all(&cache, &new)?;
                if_there(std::fs::rename(&self.kept, step.join("old")))?;
                std::fs::rename(new, &self.kept)?;
            }
            std::fs::rename(cache, self.cache())?;
        }
        // (a trial has none)
        if_there(std::fs::rename(output, &self.output))
    }

    pub(super) fn remove(self) {
        _ = std::fs::remove_dir_all(self.own);
    }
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
    let begins = beside(output, ".session-");
    let (Some(folder), Some(begins)) = (begins.parent(), begins.file_name().and_then(|it| it.to_str())) else {
        return;
    };
    let folder = if folder.as_os_str().is_empty() { Path::new(".") } else { folder };
    for entry in folder.read_dir().into_iter().flatten().flatten() {
        let name = entry.file_name();
        let process = name.to_str().and_then(|it| it.strip_prefix(begins)?.split('-').next()?.parse::<u32>().ok());
        if process.is_some_and(|it| !Path::new(&format!("/proc/{it}")).exists()) {
            _ = std::fs::remove_dir_all(entry.path());
        }
    }
}
