// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A small build, in which a step checks the library `Logic` whole, and others go on from there.

use std::collections::BTreeMap;
use std::path::PathBuf;

use crate::check::check;
use crate::library::Files;
use crate::project::Path;
use crate::project::Project;

/// Its folder has the library in `src`, and each step's cache.
pub(super) struct Build(PathBuf);

impl Build {
    pub(super) fn new(test: &str) -> Build {
        let root = std::env::temp_dir().join(format!("antt-question-{}-{test}", std::process::id()));
        std::fs::create_dir_all(root.join("src")).unwrap();
        std::fs::write(root.join("src/Lib.antt"), "pub mod Limit\n").unwrap();
        Build(root)
    }

    pub(super) fn place(&self, name: &str) -> PathBuf {
        self.0.join(name)
    }

    fn folder(&self, name: &str) -> String {
        self.place(name).to_str().unwrap().to_string()
    }

    pub(super) fn set_limit(&self, limit: u32) {
        let text = format!("from Prim.Native.Nat use ℕ\nabbrev pub limit : ℕ\nlimit = {limit}\n");
        std::fs::write(self.place("src/Limit.antt"), text).unwrap();
    }

    /// The interface, or the first error's words.
    pub(super) fn check(&self, project: Project, cache: &str) -> Result<Vec<u8>, String> {
        let report = check(project, &self.folder(cache), 2);
        match report.is_accepted() {
            true => Ok(report.interface().to_vec()),
            false => Err(report.error(0).message().to_string()),
        }
    }

    pub(super) fn check_logic(&self, cache: &str) {
        let mut project = Project::default();
        project.add_folder("Logic", &self.folder("src"));
        project.check_whole("Logic");
        self.check(project, cache).unwrap();
    }

    /// A step that exports a library of one file, over a checked `Logic`.
    pub(super) fn over(&self, checked: &str, text: &str) -> Project {
        let mut project = Project::default();
        project.add_folder("Logic", &self.folder("src"));
        project.add_cache(&self.folder(checked));

        let (mut path, mut files) = (Path::default(), Files::default());
        path.push("Own");
        files.add("Lib.antt", text, 1);
        project.add_files(&path, files);
        project.export(&path);
        project
    }

    /// By the place in the folder.
    pub(super) fn files_in(&self, folder: &str) -> BTreeMap<PathBuf, Vec<u8>> {
        let (root, mut found) = (self.place(folder), BTreeMap::new());
        let mut open = vec![root.clone()];
        while let Some(folder) = open.pop() {
            for entry in folder.read_dir().unwrap() {
                let path = entry.unwrap().path();
                match path.is_dir() {
                    true => open.push(path),
                    false => {
                        let place = path.strip_prefix(&root).unwrap().to_path_buf();
                        found.insert(place, std::fs::read(path).unwrap());
                    }
                }
            }
        }
        found
    }
}
