// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: files that don't parse are reported without a check. One begins over the last one's.

//! Steps that share one check of a folder.

use std::path::PathBuf;

use antt_facade::Error;
use antt_facade::Files;
use antt_facade::NO_LOCATION;
use antt_facade::Path;
use antt_facade::Project;

/// A test's own folder, with the library `Logic` and each step's cache.
struct Build(PathBuf);

impl Build {
    fn new(test: &str) -> Build {
        let name = format!("antt-facade-{}-{test}", std::process::id());
        let root = std::env::temp_dir().join(name);
        std::fs::create_dir_all(root.join("src")).unwrap();
        Build(root)
    }

    fn folder(&self, name: &str) -> String {
        self.0.join(name).to_str().unwrap().to_string()
    }

    fn set_limit(&self, limit: u32) {
        let text = format!("from Prim.Native.Nat use ℕ\nabbrev pub limit : ℕ\nlimit = {limit}\n");
        std::fs::write(self.0.join("src/Lib.antt"), text).unwrap();
    }

    fn check(&self, project: Project, cache: &str) -> Result<Vec<u8>, Error> {
        let report = antt_facade::check(project, &self.folder(cache), 2);
        if report.is_accepted() {
            return Ok(report.interface().to_vec());
        }
        Err(report.error(0))
    }

    fn check_logic(&self) {
        let mut project = Project::default();
        project.add_folder("Logic", &self.folder("src"));
        project.check_whole("Logic");

        // An empty interface would say that the check linked a build.
        assert!(!self.check(project, "checked").unwrap().is_empty());
    }

    /// Checks and exports a library of one file.
    fn step(&self, library: &str, below: &[&[u8]], text: &str) -> Result<Vec<u8>, Error> {
        let mut project = Project::default();
        project.add_folder("Logic", &self.folder("src"));
        project.add_cache(&self.folder("checked"));
        below.iter().for_each(|it| project.add_interface(it));

        let (mut path, mut files) = (Path::default(), Files::default());
        path.push(library);
        files.add("Lib.antt", text, NO_LOCATION);
        project.add_files(&path, files);
        project.export(&path);
        self.check(project, library)
    }
}

#[test]
fn a_file_that_does_not_parse_has_the_same_error_without_a_check() {
    let texts = [
        ("abbrev pub T : Type 1\nT = Type 0\n", true, true),
        ("abbrev pub T : Type 1\nnonsense\nT = Type 0\n", false, false),
        ("pub T : Type 1\nT = (Type 0\n", false, false),
        // It parses, and only a check finds what is wrong.
        ("pub T : Type 1\nT = Nothing\n", true, false),
    ];
    for (number, (text, parses, accepted)) in texts.into_iter().enumerate() {
        let files = || {
            let mut files = Files::default();
            files.add("Lib.antt", "pub mod Lists\n", 2);
            files.add("Lists.antt", "pub mod Sorted\n", 3);
            files.add("Lists/Sorted.antt", text, 4);
            files
        };
        let read = antt_facade::misread(&files());
        assert_eq!(read.is_accepted(), parses, "{text}");

        let (mut project, mut path) = (Project::default(), Path::default());
        path.push("Host");
        project.add_files(&path, files());
        let checked = Build::new(&format!("misread-{number}")).check(project, "cache");
        assert_eq!(checked.is_ok(), accepted, "{text}");
        if parses {
            if let Err(error) = checked {
                assert!(error.message().contains("Nothing"), "{error:?}");
            }
            continue;
        }
        let checked = checked.unwrap_err();
        assert_eq!((read.error_count(), read.error(0)), (1, checked));
        assert_eq!((read.error(0).location_id(), read.error(0).has_range()), (4, true));
    }

    // Each file is read, also after one that doesn't parse.
    let mut files = Files::default();
    files.add("Lib.antt", "nonsense\n", 3);
    files.add("Lists/Sorted.antt", "nonsense\n", 4);
    let read = antt_facade::misread(&files);
    assert_eq!([0, 1].map(|index| read.error(index).location_id()), [3, 4]);

    // Another module's syntax may be in this one, so only a check can tell.
    let mut files = Files::default();
    files.add("Lib.antt", "from Host.code use syntax ⟦◌⟧\nnonsense\n", 3);
    assert!(antt_facade::misread(&files).is_accepted());
}

#[test]
fn refuses_a_folder_that_is_not_as_it_was_hashed() {
    let build = Build::new("hashed");
    let check = |paths: &str, bytes: &[u8], cache: &str| {
        let mut project = Project::default();
        project.add_folder("Logic", &build.folder("src"));
        project.hold_folder("Logic", paths, bytes);
        project.check_whole("Logic");
        build.check(project, cache).map_err(|it| it.message().to_string())
    };
    let write = |file: &str, text: &str| std::fs::write(build.0.join("src").join(file), text).unwrap();

    write("Lib.antt", "pub mod A\n");
    write("A.antt", "");
    assert!(check("A.antt Lib.antt", b"\0pub mod A\n\0", "same").is_ok());

    let edited = check("A.antt Lib.antt", b"\n\0pub mod A\n\0", "edited");
    let added = check("Lib.antt", b"pub mod A\n\0", "added");
    std::fs::remove_file(build.0.join("src/A.antt")).unwrap();
    let removed = check("A.antt Lib.antt", b"\0pub mod A\n\0", "removed");
    for outcome in [edited, added, removed] {
        assert!(outcome.unwrap_err().contains("`Logic.A` has changed"));
    }
}

const PROOF: &str = "from Logic use limit
from Prim.Native.Nat use ◌≤◌
pub is_small : limit ≤ 1
is_small = omega
";

const USE: &str = "from First use is_small
from Logic use limit
from Prim.Native.Nat use ◌≤◌
pub again : limit ≤ 1
again = is_small
";

#[test]
fn the_cache_has_the_hashes_and_the_built_in_modules() {
    let build = Build::new("kept");
    build.set_limit(1);
    build.check_logic();

    for file in ["carried/Logic.rests", "records/built-in"] {
        assert!(build.0.join("checked").join(file).is_file(), "{file}");
    }
}

/// A check refuses a folder with a file that it doesn't know. So whoever has one leave another file there has to add its
/// name to `src/check/left.rs`, or this fails. For the compiler's own files, `tests/prover/refusals.sh` does.
#[test]
fn a_check_begins_over_all_that_the_last_one_left() {
    let build = Build::new("left");
    build.set_limit(1);
    for _ in 0..2 {
        build.check_logic();
        build.step("First", &[], PROOF).unwrap();
    }
}

/// No check begins over a symbolic link, but a file there can have another name elsewhere.
#[test]
fn a_file_with_another_name_stays_as_it_is() {
    let build = Build::new("named");
    build.set_limit(1);
    build.check_logic();
    let notes = build.0.join("notes");
    std::fs::write(&notes, "mine").unwrap();
    for name in ["link-records", "filed-modules"] {
        let place = build.0.join("checked").join(name);
        std::fs::remove_file(&place).unwrap();
        std::fs::hard_link(&notes, place).unwrap();
    }
    build.check_logic();
    assert_eq!(std::fs::read(notes).unwrap(), b"mine");
}

#[test]
fn rejects_a_theorem_about_an_older_folder() {
    let build = Build::new("older");
    build.set_limit(1);
    build.check_logic();
    let theorem = build.step("First", &[], PROOF).unwrap();
    build.step("Second", &[&theorem], USE).unwrap();

    // The cache still has the old hashes.
    build.set_limit(2);
    build.step("Third", &[], PROOF).unwrap_err();
    let stale = build.step("Fourth", &[&theorem], USE).unwrap_err();

    build.check_logic();
    let fresh = build.step("Fifth", &[&theorem], USE).unwrap_err();

    for error in [stale, fresh] {
        assert!(
            error.message().contains("one state of the sources"),
            "{error:?}"
        );
    }
}
