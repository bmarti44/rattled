// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A function that takes a path by value drops it as it returns, so after its calls. The path here removes what it
//! names, as a temporary file's does. The output is what Rust 1.100.0 prints for this, but there the first `impl` isn't
//! `unsafe`, and `Contents` has `AsRef<[u8]>` instead of `AsBytes`.

#![allow(unproved_code)]

use std::fs::{self, AsBytes, DirBuilder, File, OpenOptions, Permissions};
use std::io;
use std::os::unix::fs::{PermissionsExt, chown, lchown, symlink};
use std::os::unix::net::{UnixDatagram, UnixListener, UnixStream};
use std::path::{Path, PathBuf};

struct Temporary(PathBuf);

unsafe impl AsRef<Path> for Temporary {
    fn as_ref(&self) -> &Path {
        print!("view {}, ", name(&self.0));
        &self.0
    }
}

impl Drop for Temporary {
    fn drop(&mut self) {
        let is_there = fs::symlink_metadata(&self.0).is_ok();
        print!("drop {} that is {}, ", name(&self.0), if is_there { "there" } else { "gone" });
        let _ = fs::remove_file(&self.0);
        let _ = fs::remove_dir(&self.0);
    }
}

struct Contents;

impl AsBytes for Contents {
    fn as_bytes(&self) -> &[u8] {
        print!("view contents, ");
        b"text"
    }
}

impl Drop for Contents {
    fn drop(&mut self) {
        print!("drop contents, ");
    }
}

fn name(path: &Path) -> String {
    path.file_name().map_or(String::new(), |it| it.to_string_lossy().replace('\0', "?"))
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

fn link(name: &str) -> Temporary {
    symlink("target", name).unwrap();
    new(name)
}

fn files() {
    show("File::open", File::open(file("a")));
    show("File::create", File::create(new("a")));
    show("File::create_new", File::create_new(new("a")));
    show("OpenOptions::open", OpenOptions::new().append(true).open(file("a")));
    show("OpenOptions::open with no access", OpenOptions::new().open(file("a")));
    show("read", fs::read(file("a")));
    show("read_to_string", fs::read_to_string(file("a")));
    show("write", fs::write(new("a"), Contents));
    show("write to a bad path", fs::write(new("a\0"), Contents));
    show("copy", fs::copy(file("a"), new("b")));
    show("copy from nothing", fs::copy(new("a"), new("b")));
    show("rename", fs::rename(file("a"), new("b")));
    show("remove_file", fs::remove_file(file("a")));
}

fn directories() {
    show("create_dir", fs::create_dir(new("a")));
    show("create_dir_all", fs::create_dir_all(new("a")));
    show("DirBuilder::create", DirBuilder::new().create(new("a")));
    show("read_dir", fs::read_dir(directory("a")));
    show("remove_dir", fs::remove_dir(directory("a")));
    show("remove_dir_all", fs::remove_dir_all(directory("a")));
}

fn attributes() {
    show("metadata", fs::metadata(file("a")));
    show("symlink_metadata", fs::symlink_metadata(link("a")));
    show("exists", fs::exists(file("a")).map(|it| assert!(it)));
    show("set_permissions", fs::set_permissions(file("a"), Permissions::from_mode(0o600)));
    show("chown", chown(file("a"), None, None));
    show("lchown", lchown(link("a"), None, None));
}

fn links() {
    show("hard_link", fs::hard_link(file("a"), new("b")));
    show("hard_link of a bad path", fs::hard_link(new("a\0"), new("b")));
    show("symlink", symlink(new("a"), new("b")));
    show("symlink to a bad path", symlink(new("a\0"), new("b")));
    show("read_link", fs::read_link(link("a")));
    show("canonicalize", fs::canonicalize(file("a")));
    show("absolute", std::path::absolute(file("a")));
}

fn sockets() -> io::Result<()> {
    show("UnixListener::bind", UnixListener::bind(new("a")));
    let _listener = UnixListener::bind("a")?;
    show("UnixStream::connect", UnixStream::connect(new("a")));

    show("UnixDatagram::bind", UnixDatagram::bind(new("a")));
    let sender = UnixDatagram::unbound()?;
    let receiver = UnixDatagram::bind("a")?;
    show("UnixDatagram::send_to", sender.send_to(b"text", new("a")));
    drop(receiver);
    let _receiver = UnixDatagram::bind("a")?;
    show("UnixDatagram::connect", sender.connect(new("a")));
    Ok(())
}

fn main() -> io::Result<()> {
    let room = std::env::temp_dir().join(format!("kept_paths-{}", std::process::id()));
    fs::create_dir(&room)?;
    std::env::set_current_dir(&room)?;
    files();
    directories();
    attributes();
    links();
    sockets()?;

    fs::create_dir("inner")?;
    show("set_current_dir", std::env::set_current_dir(Temporary(room.join("inner"))));
    fs::remove_dir(&room)
}
