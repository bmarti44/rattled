// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A host may have antt in a dynamic library. The cache then has to tell two libraries apart that lie beside one
//! executable, as it does two executables: otherwise one would take for checked what only the other has checked.
//! On Linux antt is always in the executable.
#![cfg(target_os = "macos")]

use std::path::{Path, PathBuf};
use std::process::Command;

/// A host in C, which knows nothing of antt: it loads the library `argv[1]` and prints what its function `argv[2]`
/// gives back.
const HOST: &str = r#"
#include <dlfcn.h>
#include <stdio.h>
int main(int argc, char **argv) {
  void *library = dlopen(argv[1], RTLD_NOW);
  const char *(*stamp)(void) = library ? dlsym(library, argv[2]) : 0;
  if (!stamp) return fputs(dlerror(), stderr), 1;
  return fputs(stamp(), stdout) < 0;
}
"#;

/// What a program prints, which has to end well.
fn said(program: &mut Command) -> String {
    let out = program.output().expect("the program starts");
    assert!(out.status.success(), "{program:?}: {out:?}");
    String::from_utf8(out.stdout).expect("UTF-8")
}

/// The library, which a `cargo test` of everything builds with the other examples.
fn library() -> PathBuf {
    let own = std::env::current_exe().expect("this test's path");
    own.ancestors()
        .map(|it| it.join("examples/libin_a_library.dylib"))
        .find(|it| it.exists())
        .expect("the library: run `cargo build -p antt-elab --example in_a_library` first")
}

/// Where the UUID is: it follows its load command's kind and size.
fn uuid_at(file: &[u8]) -> usize {
    let command = b"\x1b\0\0\0\x18\0\0\0";
    file.windows(command.len())
        .position(|it| it == command)
        .expect("a UUID")
        + command.len()
}

/// The UUID of a file, as a stamp writes it.
fn uuid(file: &Path) -> String {
    let bytes = std::fs::read(file).expect("the file");
    let at = uuid_at(&bytes);
    bytes[at..at + 16]
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect()
}

#[test]
fn two_libraries_beside_one_executable_share_no_cache() {
    let folder = std::env::temp_dir().join(format!("antt-in-a-library-{}", std::process::id()));
    std::fs::create_dir_all(&folder).expect("a folder");
    let (source, host) = (folder.join("host.c"), folder.join("host"));
    std::fs::write(&source, HOST).expect("write the host");
    said(Command::new("cc").arg("-o").arg(&host).arg(&source));

    // Another library: Apple's linker gives each content a UUID of its own.
    let first = library();
    let mut bytes = std::fs::read(&first).expect("the library");
    let at = uuid_at(&bytes);
    bytes[at] ^= 1;
    let second = folder.join("another.dylib");
    std::fs::write(&second, &bytes).expect("write the other library");
    // (macOS loads no library whose bytes don't fit its signature)
    let sign = ["--force", "--sign", "-"];
    said(Command::new("codesign").args(sign).arg(&second));

    // Rust's name of the function, without the underscore that every name has in a file
    let names = said(Command::new("nm").arg("-gUj").arg(&first));
    let name = names
        .lines()
        .find(|it| it.contains("antt_stamp_of_this_library"))
        .and_then(|it| it.strip_prefix('_'))
        .expect("the library's function");

    // A library's stamp ends with its own id and then with its executable's.
    let stamp = |library: &Path| said(Command::new(&host).arg(library).arg(name));
    let (sources, _) = antt_elab::artifact::kernel_build()
        .rsplit_once(".bid-")
        .expect("a build id");
    let expected = |library: &Path| format!("{sources}.bid-{}{}", uuid(library), uuid(&host));
    assert_eq!(stamp(&first), expected(&first));
    assert_eq!(stamp(&second), expected(&second));
    assert_ne!(stamp(&first), stamp(&second));
    std::fs::remove_dir_all(&folder).expect("remove the folder");
}
