// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Leaves a file for each check, which says how it was answered. ../../../../../../tools/ci/both_ways.py reads them.
//!
//! The file is called `NAME.XXXXXXXX`, where NAME is that of the question, or `none`. It is there before antt is asked, and once
//! the check is through, the name ends in `.ended`, also if the two ways differ. The first line is the folder in which the check
//! writes, and the second says how it is answered. Each other line has a word and then what that says.
//!
//! What the two ways left if they differ is in the folder `differs`, below the mark's name.

use std::fs::File;
use std::fs::OpenOptions;
use std::hash::BuildHasher;
use std::hash::RandomState;
use std::io;
use std::io::Write;
use std::path::Path;
use std::path::PathBuf;

use antt_text::hash::Digest;

/// The variable that names the marks' folder. Without it there are none.
const FOLDER: &str = "RATTLED_QUESTIONS";

pub(super) fn folder() -> Option<PathBuf> {
    std::env::var_os(FOLDER).map(PathBuf::from)
}

/// A fault of ours can make all steps differ, and a few of them say enough. Some leave over a gigabyte.
const MOST_KEPT: usize = 3;

pub(super) struct Mark(Option<PathBuf>);

impl Mark {
    pub(super) fn begin(folder: Option<&Path>, name: Option<Digest>, lines: &[String]) -> io::Result<Mark> {
        let Some(folder) = folder else {
            return Ok(Mark(None));
        };
        let (mut file, new, ending) = new_file_in(folder)?;
        write_all(&mut file, lines)?;
        let name = name.map_or("none".to_string(), |it| it.to_hex());
        let mark = folder.join(format!("{name}.{ending}"));
        // Whoever looks in between sees a whole mark or none.
        std::fs::rename(new, &mark)?;
        Ok(Mark(Some(mark)))
    }

    /// A new folder for what this check leaves, unless there is no mark or there are enough of them.
    pub(super) fn place_to_keep(&self) -> io::Result<Option<PathBuf>> {
        let Some(mark) = &self.0 else {
            return Ok(None);
        };
        let all = mark.with_file_name("differs");
        std::fs::create_dir_all(&all)?;
        if all.read_dir()?.count() >= MOST_KEPT {
            return Ok(None);
        }
        let place = all.join(mark.file_name().unwrap_or_default());
        std::fs::create_dir(&place)?;
        Ok(Some(place))
    }

    pub(super) fn end(self, lines: &[String]) -> io::Result<()> {
        let Some(mark) = self.0 else {
            return Ok(());
        };
        write_all(&mut OpenOptions::new().append(true).open(&mark)?, lines)?;
        let mut ended = mark.clone().into_os_string();
        ended.push(".ended");
        std::fs::rename(mark, ended)
    }
}

fn write_all(file: &mut File, lines: &[String]) -> io::Result<()> {
    let lines = lines.iter().map(|it| it.replace('\n', " ") + "\n");
    file.write_all(String::from_iter(lines).as_bytes())
}

/// Steps can run beside each other, and each may have the same process id in a namespace of its own.
fn new_file_in(folder: &Path) -> io::Result<(File, PathBuf, String)> {
    loop {
        let ending = format!("{:08x}", RandomState::new().hash_one(0) as u32);
        let new = folder.join(format!("new.{ending}"));
        match OpenOptions::new().write(true).create_new(true).open(&new) {
            Err(error) if error.kind() == io::ErrorKind::AlreadyExists => {}
            file => return Ok((file?, new, ending)),
        }
    }
}
