// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A name leads to a file only as the folder's listing spells it, also where the file system takes other capitals for the same
//! name, as macOS's does by default. So a project that checks on one system checks on the others.

mod common;

use std::path::Path;
use std::process::Command;

const T: &str = "abbrev pub t : Type 1\nt = Type 0\n";

/// Each file of a project, with its text.
type Files<'a> = &'a [(&'a str, &'a str)];

/// Whether antt takes `what` in a new project of these files, and what it says.
fn check(files: Files<'_>, what: &str) -> (bool, String) {
    let dir =
        Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("antt-spelled-{}", common::unique()));
    for (file, text) in files {
        let at = dir.join(file);
        std::fs::create_dir_all(at.parent().expect("a folder")).expect("made");
        std::fs::write(at, text).expect("written");
    }
    let out = Command::new(common::antt_program())
        .current_dir(&dir)
        .env("ANTT_CACHE_DIR", dir.join("cache"))
        .args(["check", what])
        .output()
        .expect("antt runs");
    let _ = std::fs::remove_dir_all(&dir);
    let said = String::from_utf8_lossy(&out.stdout) + String::from_utf8_lossy(&out.stderr);
    println!("== {files:?} {what}: {}\n{said}", out.status);
    (out.status.success(), said.into_owned())
}

const PROJECT: (&str, &str) = ("antt-project.json", r#"{"name": "l"}"#);

/// `D.K` has its file beside its folder, where the file of its child `lib` lies. That one isn't `D.K`'s own second file, `Lib.antt`.
#[test]
fn a_child_named_lib_is_no_second_file() {
    let k = format!("pub mod lib\n\n{T}");
    let files = [
        PROJECT,
        ("src/Lib.antt", "pub mod D\n"),
        ("src/D.antt", "pub mod K\n"),
        ("src/D/K.antt", &k),
        ("src/D/K/lib.antt", T),
    ];
    for what in [".", "src/D/K.antt", "src/D/K/lib.antt"] {
        assert!(check(&files, what).0, "{what}");
    }
}

/// Each project names something in other capitals than its folder does. The error has the name that is there, or the system says that there is no such file.
#[test]
fn a_name_in_other_capitals_is_refused() {
    let base = ("base/antt-project.json", r#"{"name": "base"}"#);
    let base_root = ("base/src/Lib.antt", T);
    let mounts = r#"{"name": "l", "mounts": {"base": "Base"}}"#;
    let all: [(&str, Files<'_>, &str, &str); 10] = [
        (
            "a module's file",
            &[PROJECT, ("src/Lib.antt", "pub mod a\n"), ("src/A.antt", T)],
            ".",
            "A.antt",
        ),
        (
            "a module that the file to check imports",
            &[
                PROJECT,
                ("src/Lib.antt", "pub mod a\nfrom l.a use t\n"),
                ("src/A.antt", T),
            ],
            "src/Lib.antt",
            "A.antt",
        ),
        (
            "the folder of a module's children",
            &[
                PROJECT,
                ("src/Lib.antt", "pub mod d\n"),
                ("src/d.antt", "pub mod K\n"),
                ("src/D/K.antt", T),
            ],
            ".",
            "D",
        ),
        (
            "a file in the folder of its children",
            &[
                PROJECT,
                ("src/Lib.antt", "pub mod d\n"),
                ("src/D/Lib.antt", T),
            ],
            ".",
            "D",
        ),
        (
            "the library's root",
            &[PROJECT, ("src/lib.antt", T)],
            "src/Lib.antt",
            "lib.antt",
        ),
        (
            "the file to check",
            &[PROJECT, ("src/Lib.antt", "pub mod A\n"), ("src/A.antt", T)],
            "src/a.antt",
            "A.antt",
        ),
        (
            "the source root",
            &[PROJECT, ("Src/Lib.antt", T)],
            ".",
            "Src",
        ),
        (
            "a mounted library's folder",
            &[
                ("antt-project.json", mounts),
                ("src/Lib.antt", T),
                base,
                base_root,
            ],
            ".",
            "base",
        ),
        (
            "a mounted library's project file",
            &[
                (
                    "app/antt-project.json",
                    r#"{"name": "l", "mounts": {"base": "../base"}}"#,
                ),
                ("app/src/Lib.antt", T),
                ("base/Antt-Project.json", r#"{"name": "base"}"#),
                base_root,
            ],
            "app",
            "Antt-Project.json",
        ),
        // (macOS takes these two for one name. The error has only the one that isn't there.)
        (
            "a letter for two others",
            &[
                PROJECT,
                ("src/Lib.antt", "pub mod ass\n"),
                ("src/aß.antt", T),
            ],
            "src/ass.antt",
            "ass.antt",
        ),
    ];
    let wrong = Vec::from_iter(all.iter().filter_map(|(which, files, what, right)| {
        let (taken, said) = check(files, what);
        let right = format!("`{right}`");
        let says = said.contains(&right) || said.contains("No such file or directory");
        (taken || !says).then(|| format!("{which}: taken: {taken}, says {right}: {says}"))
    }));
    assert!(wrong.is_empty(), "{wrong:#?}");
}
