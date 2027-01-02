// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A check that leaves no module's file gives what any other gives, and nobody takes its cache for an empty one.

use std::path::PathBuf;

use antt_facade::Files;
use antt_facade::Module;
use antt_facade::Path;
use antt_facade::Project;
use antt_facade::Report;
use antt_facade::Term;

/// Enough definitions for the module to be divided.
const COUNT: u32 = 256;
const FILE: u32 = 1000;
const MARK: &str = "no-module-files";
const REFUSED: &str = "has no module files, since its step ran with `--no-module-files`; run that step without it, and with another output";

fn path(name: &str) -> Path {
    let mut path = Path::default();
    name.split('.').for_each(|part| path.push(part));
    path
}

fn cache(test: &str) -> PathBuf {
    std::env::temp_dir().join(format!("antt-facade-{}-no-files-{test}", std::process::id()))
}

fn natural() -> Term {
    Term::global(path("Prim.Native.Nat"), "ℕ")
}

/// Two generated modules and an author's file, which cites them. `wrong` names a definition that is false.
fn project(wrong: Option<u32>, text: &str, exports: &[&str]) -> Project {
    let mut project = Project::default();
    for (library, first) in [("Private", COUNT), ("Public", 0)] {
        let mut module = Module::default();
        for index in 0..COUNT {
            let body = match wrong == Some(first + index) {
                true => Term::Universe(0),
                false => Term::Number(index.into()),
            };
            module.define(&format!("n{index}"), natural(), body, false, first + index);
        }
        project.add_module(&path(library), module);
    }
    let mut files = Files::default();
    files.add("Lib.antt", text, FILE);
    project.add_files(&path("User"), files);
    exports.iter().for_each(|it| project.export(&path(it)));
    project
}

const TEXT: &str = "use Public as public\nuse Private as private\nfrom Prim.Native.Nat use ℕ\n
data Is : ℕ → Type 0 where\n  is : (n : ℕ) → Is n\n
one : Is public.n7\none = is 7\ntwo : Is private.n9\ntwo = is 9\n";

fn check(mut project: Project, leaves_files: bool, cache: &std::path::Path) -> Report {
    if !leaves_files {
        project.leave_no_files();
    }
    antt_facade::check(project, cache.to_str().unwrap(), 4)
}

fn names_in(folder: &std::path::Path) -> Vec<String> {
    let entries = std::fs::read_dir(folder).unwrap();
    entries.map(|it| it.unwrap().file_name().into_string().unwrap()).collect()
}

/// All that a report says.
fn said(report: &Report) -> (bool, Vec<u8>, Vec<(String, u32, u32, u32)>) {
    let errors = (0..report.error_count()).map(|it| report.error(it));
    let errors = errors.map(|it| (it.message().to_string(), it.location_id(), it.start(), it.end()));
    let interface = if report.is_accepted() { report.interface().to_vec() } else { Vec::new() };
    (report.is_accepted(), interface, errors.collect())
}

/// Checks it with files and without, each in a cache of its own, and gives what both say.
fn with_and_without(test: &str, project: impl Fn() -> Project) -> (bool, Vec<u8>, Vec<(String, u32, u32, u32)>) {
    let [with, without] = [true, false].map(|leaves_files| {
        let cache = cache(&format!("{test}-{leaves_files}"));
        let said = said(&check(project(), leaves_files, &cache));
        let names = names_in(&cache);
        match leaves_files {
            true => assert!(names.iter().any(|it| it.ends_with(".oantt")) && !names.contains(&MARK.to_string())),
            false => assert_eq!(names, [MARK]),
        }
        said
    });
    assert_eq!(with, without, "{test}");
    without
}

#[test]
fn it_exports_the_same() {
    for exports in [&["User"][..], &["Public", "User"], &["Private", "Public", "User"]] {
        let test = format!("exports-{}", exports.len());
        let (is_accepted, interface, _) = with_and_without(&test, || project(None, TEXT, exports));
        assert!(is_accepted && !interface.is_empty());
    }
}

#[test]
fn it_refuses_the_same_in_the_same_words() {
    let wrong_text = TEXT.replace("is 9", "is 8");
    let mut all = Vec::new();
    // An exported module is divided in layers, and an error there is looked for once more in the whole module.
    for (index, exports) in [&["User"][..], &["Private", "Public"]].iter().enumerate() {
        for wrong in [0, 5, COUNT - 1, COUNT, COUNT + 77] {
            let test = format!("wrong-{index}-{wrong}");
            all.push(with_and_without(&test, || project(Some(wrong), TEXT, exports)));
        }
        all.push(with_and_without(&format!("text-{index}"), || project(None, &wrong_text, exports)));
        all.push(with_and_without(&format!("hole-{index}"), || project(None, &TEXT.replace("is 7", "?"), exports)));
    }
    for (is_accepted, _, errors) in all {
        assert!(!is_accepted && !errors.is_empty());
    }
}

#[test]
fn no_later_check_takes_its_cache() {
    let first = cache("first");
    assert!(check(project(None, TEXT, &["User"]), false, &first).is_accepted());
    let note = std::fs::read_to_string(first.join(MARK)).unwrap();
    assert!(note.ends_with("run the step without that option, and with another output.\n"), "{note}");

    // With another's file in it, it still says that it has none.
    let other = cache("other");
    assert!(check(project(None, TEXT, &["User"]), true, &other).is_accepted());
    for has_others in [false, true] {
        if has_others {
            std::fs::copy(other.join("User.oantt"), first.join("User.oantt")).unwrap();
        }
        let over = check(project(None, TEXT, &["User"]), true, &first);
        assert!(over.error(0).message().contains(REFUSED), "{}", over.error(0).message());

        for leaves_files in [true, false] {
            let mut later = project(None, TEXT, &["User"]);
            later.add_cache(first.to_str().unwrap());
            let later = check(later, leaves_files, &cache(&format!("later-{has_others}-{leaves_files}")));
            assert!(later.error(0).message().contains(REFUSED), "{}", later.error(0).message());
        }
    }

    assert!(antt_facade::empty_cache(first.to_str().unwrap()));
    assert!(check(project(None, TEXT, &["User"]), true, &first).is_accepted());
    assert!(first.join("User.oantt").is_file());
}

#[test]
fn it_begins_in_an_empty_cache() {
    let cache = cache("used");
    assert!(check(project(None, TEXT, &["User"]), true, &cache).is_accepted());
    let before = names_in(&cache).len();
    let refused = check(project(None, TEXT, &["User"]), false, &cache);
    assert!(refused.error(0).message().contains("has files already"), "{}", refused.error(0).message());
    assert_eq!(names_in(&cache).len(), before);

    // Nothing but its own mark may be there, as when a step begins again.
    assert!(antt_facade::empty_cache(cache.to_str().unwrap()));
    for _ in 0..2 {
        assert!(check(project(None, TEXT, &["User"]), false, &cache).is_accepted());
    }
}

/// As a step does that has antt compute what an `asm fn` assembles to.
#[test]
fn a_step_can_check_again_over_what_it_exported() {
    let computed = |leaves_files| {
        let cache = cache(&format!("again-{leaves_files}"));
        let first = check(project(None, TEXT, &["Public"]), leaves_files, &cache);
        assert!(first.is_accepted());
        let (mut second, mut wanted) = (Project::default(), Module::default());
        second.add_interface(first.interface());
        wanted.define("again", natural(), Term::global(path("Public"), "n7"), false, 0);
        second.add_module(&path("Last"), wanted);
        second.add_module(&path("Nothing"), Module::default());
        second.export(&path("Nothing"));
        second.compute(&path("Last"), "again");
        let second = check(second, leaves_files, &cache);
        let bytes = Vec::from_iter((0..second.computed_count()).map(|it| second.computed(it).to_vec()));
        assert!(leaves_files || names_in(&cache) == [MARK]);
        (said(&second), bytes)
    };
    assert_eq!(computed(true), computed(false));
}

#[test]
fn a_check_of_whole_folders_leaves_its_files() {
    let folder = cache("folder");
    std::fs::create_dir_all(&folder).unwrap();
    std::fs::write(folder.join("Lib.antt"), "from Prim.Native.Nat use ℕ\npub low : ℕ\nlow = 0\n").unwrap();
    let whole = || {
        let mut project = Project::default();
        project.add_folder("Low", folder.to_str().unwrap());
        project.check_whole("Low");
        project
    };
    let refused = check(whole(), false, &cache("whole-without"));
    assert!(refused.error(0).message().contains("can't leave none"), "{}", refused.error(0).message());
    assert!(check(whole(), true, &cache("whole-with")).is_accepted());
}
