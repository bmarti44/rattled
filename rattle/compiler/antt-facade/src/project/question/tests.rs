// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A small build, in which a step checks the library `Logic` whole, and others go on from there.

use std::collections::BTreeMap;
use std::collections::BTreeSet;
use std::fs;
use std::path::PathBuf;
use std::sync::Mutex;

use antt_elab::artifact::resealed;

use crate::check::check;
use crate::library::Files;
use crate::project::Path;
use crate::project::Project;

/// A claim about the library's limit, which holds if that is 1.
pub(crate) const IS_SMALL: &str = "from Logic.Limit use limit
from Prim.Native.Nat use ◌≤◌
pub is_small : limit ≤ 1
is_small = omega
";

pub(crate) fn path(names: &str) -> Path {
    Path::new(names.split('.').map(String::from).collect())
}

/// Its folder has the library in `src`, and each step's cache.
pub(crate) struct Build(pub(crate) PathBuf);

impl Build {
    /// Tests run at the same time, so each needs a name of its own.
    pub(crate) fn new(test: &str) -> Build {
        static TAKEN: Mutex<BTreeSet<String>> = Mutex::new(BTreeSet::new());
        let is_new = TAKEN.lock().unwrap().insert(test.to_string());
        assert!(is_new, "two tests have the folder `{test}`");
        let root = std::env::temp_dir().join(format!("antt-question-{}-{test}", std::process::id()));
        fs::create_dir_all(root.join("src")).unwrap();
        fs::write(root.join("src/Lib.antt"), "pub mod Limit\n").unwrap();
        Build(root)
    }

    pub(crate) fn place(&self, name: &str) -> PathBuf {
        self.0.join(name)
    }

    pub(crate) fn folder(&self, name: &str) -> String {
        self.place(name).to_str().unwrap().to_string()
    }

    pub(crate) fn set_limit(&self, limit: u32) {
        let text = format!("from Prim.Native.Nat use ℕ\nabbrev pub limit : ℕ\nlimit = {limit}\n");
        fs::write(self.place("src/Limit.antt"), text).unwrap();
    }

    /// The library is read from its folder, and has to stay as it is now.
    fn with_logic(&self) -> Project {
        let mut project = Project::default();
        project.add_folder("Logic", &self.folder("src"));
        let text = |name| fs::read_to_string(self.place("src").join(name)).unwrap() + "\0";
        project.hold_folder(
            "Logic",
            "Lib.antt Limit.antt",
            (text("Lib.antt") + &text("Limit.antt")).as_bytes(),
        );
        project
    }

    /// The interface, or the first error's words.
    pub(crate) fn check(&self, project: Project, cache: &str) -> Result<Vec<u8>, String> {
        let report = check(project, &self.folder(cache), 2);
        match report.is_accepted() {
            true => Ok(report.interface().to_vec()),
            false => Err(report.error(0).message().to_string()),
        }
    }

    pub(crate) fn check_logic(&self, cache: &str) {
        let mut project = self.with_logic();
        project.check_whole("Logic");
        self.check(project, cache).unwrap();
    }

    /// The file of the limit then says 2. Its own sums are right, and it states the text, which says 1.
    pub(crate) fn forge_limit(&self, checked: &str) {
        self.set_limit(2);
        self.check_logic("forger");
        self.set_limit(1);
        for file in self.files_in("forger").keys().filter(|it| it.starts_with("carried")) {
            fs::copy(self.place("forger").join(file), self.place(checked).join(file)).unwrap();
        }
        let [own, other] = [checked, "forger"].map(|it| self.place(it).join("Logic.Limit.oantt"));
        let source_in = |file: &[u8]| {
            let mut lines = file.split(|it| *it == b'\n');
            lines.find(|it| it.starts_with(b"--@ source ")).unwrap().to_vec()
        };
        let other = fs::read(other).unwrap();
        let (source, at) = (source_in(&fs::read(&own).unwrap()), source_in(&other));
        let at = other.windows(at.len()).position(|it| it == at).unwrap();
        let forged = [&other[..at], &source, &other[at + source.len()..]].concat();
        fs::write(own, resealed(&forged).unwrap()).unwrap();
    }

    /// A step that exports a library of one file, over a checked `Logic`.
    pub(crate) fn over(&self, checked: &str, text: &str) -> Project {
        let mut project = self.with_logic();
        project.add_cache(&self.folder(checked));

        let (path, mut files) = (path("Own"), Files::default());
        files.add("Lib.antt", text, 1);
        project.add_files(&path, files);
        project.export(&path);
        project
    }

    /// By the place in the folder, if that is there.
    pub(crate) fn files_in(&self, folder: &str) -> BTreeMap<PathBuf, Vec<u8>> {
        let (root, mut found) = (self.place(folder), BTreeMap::new());
        let mut open = Vec::from_iter(root.exists().then(|| root.clone()));
        while let Some(folder) = open.pop() {
            for entry in folder.read_dir().unwrap() {
                let path = entry.unwrap().path();
                match path.is_dir() {
                    true => open.push(path),
                    false => {
                        let place = path.strip_prefix(&root).unwrap().to_path_buf();
                        found.insert(place, fs::read(path).unwrap());
                    }
                }
            }
        }
        found
    }
}

impl Drop for Build {
    fn drop(&mut self) {
        fs::remove_dir_all(&self.0).unwrap();
    }
}

#[test]
fn an_import_resealed_around_a_different_proof_changes_the_name() {
    let b = Build::new("other_proof");
    b.set_limit(1);
    b.check_logic("logic");
    let name = || super::name(&b.over("logic", IS_SMALL), &b.place("out"), 2, "normal").unwrap();
    let original = name();
    b.forge_limit("logic");
    assert_ne!(original, name());
}
