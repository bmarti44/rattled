// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Leaves a file for each check, which says how it was answered. ../../../../../../tools/ci/both_ways.py reads them.
//!
//! The file is called `NAME.XXXXXXXX`, where NAME is that of the question, or `none`. It is there before antt is asked, and once
//! the check is through, the name ends in `.ended`. The first line is the folder in which the check writes, and the second says how
//! it is answered. Each other line has a word and then what that says.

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

pub(super) struct Mark(Option<PathBuf>);

impl Mark {
    pub(super) fn begin(name: Option<Digest>, lines: &[String]) -> io::Result<Mark> {
        match std::env::var_os(FOLDER) {
            Some(folder) => Mark::begin_in(folder.as_ref(), name, lines),
            None => Ok(Mark(None)),
        }
    }

    pub(super) fn begin_in(folder: &Path, name: Option<Digest>, lines: &[String]) -> io::Result<Mark> {
        let (mut file, new, ending) = new_file_in(folder)?;
        write_all(&mut file, lines)?;
        let name = name.map_or("none".to_string(), |it| it.to_hex());
        let mark = folder.join(format!("{name}.{ending}"));
        // Whoever looks in between sees a whole mark or none.
        std::fs::rename(new, &mark)?;
        Ok(Mark(Some(mark)))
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
