// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! As `kept_paths`, for the functions of `File` that Rust doesn't have. Each prints what `kept_paths` has for the
//! function of `fs` that does the same, and those lines are Rust's.

#![allow(unproved_code)]

use std::fs::{self, File};
use std::io;
use std::path::{Path, PathBuf};

struct Temporary(PathBuf);

unsafe impl AsRef<Path> for Temporary {
    fn as_ref(&self) -> &Path {
        print!("view {}, ", self.0.display());
        &self.0
    }
}

impl Drop for Temporary {
    fn drop(&mut self) {
        let is_there = fs::symlink_metadata(&self.0).is_ok();
        print!("drop {} that is {}, ", self.0.display(), if is_there { "there" } else { "gone" });
        let _ = fs::remove_file(&self.0);
        let _ = fs::remove_dir(&self.0);
    }
}

fn show<T>(function: &str, answer: io::Result<T>) {
    match answer {
        Ok(_) => println!("{function}: done"),
        Err(error) => println!("{function}: {:?}", error.kind()),
    }
}

/// A path to nothing yet.
fn new(name: &str) -> Temporary {
    Temporary(PathBuf::from(name))
}

fn file(name: &str) -> Temporary {
    fs::write(name, "text").unwrap();
    new(name)
}

fn directory(name: &str) -> Temporary {
    fs::create_dir(name).unwrap();
    new(name)
}

fn main() -> io::Result<()> {
    let room = std::env::temp_dir().join(format!("kept_file_paths-{}", std::process::id()));
    fs::create_dir(&room)?;
    std::env::set_current_dir(&room)?;

    // Each asks that Linux can take the path, as it can "a" and "b", and that the program's claim on its files allows the
    // call. This program claims nothing.
    show("File::metadata_of", unsafe { File::metadata_of(file("a")) });
    show("File::rename", unsafe { File::rename(file("a"), new("b")) });
    show("File::remove", unsafe { File::remove(file("a")) });
    show("File::create_dir", unsafe { File::create_dir(new("a")) });
    show("File::remove_dir", unsafe { File::remove_dir(directory("a")) });
    fs::remove_dir(&room)
}
