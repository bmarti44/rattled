// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Names all that a check hands to antt by its contents, so that two checks of one key judge the same thing.
//!
//! Nothing is kept under such a key, and no check goes by it. With `SAYS` set, a check writes it to standard error with
//! what it is made of. So a trial can see whether two builds of the compiler hand over the same.
//!
//! No type is taken apart with `..`, and the others derive [`Hash`]. So a new field counts, or doesn't compile.

use std::hash::Hash;
use std::io::Write;
use std::path::Path;
use std::path::PathBuf;
use std::time::Instant;

use antt_elab::artifact::build_unidentified_because;
use antt_elab::artifact::kernel_build;
use antt_text::hash::Sha256;

use crate::library::Library;
use crate::library::Source;
use crate::module::Bytes;
use crate::module::Definition;
use crate::project::Project;
use crate::threads;

const SAYS: &str = "RATTLED_SAYS_WHAT_IT_HANDS_OVER";

/// Changes with what a key is made of.
const FORM: u32 = 1;

/// Begins each line.
const LABEL: &str = "handed over:";

/// How much of a definition's sum is written. The key has all of it.
const SHOWN: usize = "sha256:".len() + 12;

/// Comes before anything is divided. Folders and interfaces are read here, and antt reads them again during the check.
pub(super) fn say(project: &Project, cache: &Path, threads: usize) {
    let variables = variables();
    if !variables.iter().any(|it| it == SAYS) {
        return;
    }

    let start = Instant::now();
    let mut text = match Parts::of(project, threads, &variables) {
        Ok(parts) => parts.written(),
        Err(why) => format!("{LABEL} no key, since {why}\n"),
    };
    let is_new = cache.read_dir().map_or(true, |mut it| it.next().is_none());
    let own = if is_new { "empty" } else { "not empty" };
    text += &format!("{LABEL} its own folder is {own}; this took {} ms\n", start.elapsed().as_millis());
    // Nobody is left to tell if this fails.
    _ = std::io::stderr().lock().write_all(text.as_bytes());
}

/// The names of those that this process began with. A program that starts without Rust's own library may have no others.
fn variables() -> Vec<String> {
    let all = std::fs::read("/proc/self/environ").unwrap_or_default();
    let names = all.split(|it| *it == 0).filter_map(|it| it.split(|it| *it == b'=').next());
    names.map(|it| String::from_utf8_lossy(it).into_owned()).collect()
}

/// What the key is made of, each with a name.
#[derive(Default)]
struct Parts {
    sums: Vec<(String, String)>,
    /// For each of them, how many milliseconds it took.
    times: Vec<u128>,
    /// These only show where two keys part.
    definitions: Vec<String>,
}

impl Parts {
    fn of(project: &Project, threads: usize, variables: &[String]) -> Result<Parts, String> {
        // Most are for messages, counts and tests, but none has a place in a key.
        if let Some(name) = variables.iter().find(|it| it.starts_with("ANTT_")) {
            return Err(format!("{name} is set"));
        }
        if let Some(why) = build_unidentified_because() {
            return Err(format!("antt can't tell which build it is: {why}"));
        }

        // The threads only look for damage, which the interfaces' sums show too.
        let Project {
            folders,
            hashed,
            whole,
            axioms,
            caches,
            interfaces,
            looking_for_damage: _,
            shared,
            passed_on,
            records,
            libraries,
            exports,
            reported_alone,
            indirect,
            computed,
            described,
            handles,
            redirects,
            floors,
            homes,
            stand_in_tables,
            typed_by,
            greater_number,
            has_few_mounts,
            problems,
        } = project;

        // The build has antt, its kernels, this crate and their limits. The number of threads decides how modules are
        // divided.
        let mut parts = Parts::default();
        parts.add("form", || Ok(FORM))?;
        parts.add("build", || Ok(kernel_build()))?;
        parts.add("threads", || Ok(threads))?;

        // A path is only where a folder is, so what is there stands for it, in its place in the list.
        for (name, folder) in folders {
            parts.add(&format!("folder {name}"), || {
                let is_held = hashed.libraries.contains_key(name);
                let read = if is_held { None } else { Some(sum_below(folder, threads)?) };
                Ok((name, read))
            })?;
        }
        for (index, folder) in caches.iter().enumerate() {
            parts.add(&format!("checked folder {index}"), || sum_below(folder, threads))?;
        }
        for (index, (interface, is_passed_on)) in interfaces.iter().enumerate() {
            let read = || interface.sum().map_err(|error| format!("can't read an interface: {error}"));
            parts.add(&format!("interface {index}"), || Ok((read()?, is_passed_on)))?;
        }
        parts.add("texts of folders", || Ok(hashed))?;
        parts.add("records", || Ok(records))?;
        for library in libraries {
            parts.add_library(library, threads)?;
        }

        let axioms = Vec::from_iter(axioms.iter().map(|(it, library)| (&it.module, &it.name, library)));
        parts.add("axioms", || Ok(axioms))?;
        parts.add("whole", || Ok(whole))?;
        parts.add("shared", || Ok(shared))?;
        parts.add("passed on", || Ok(passed_on))?;
        parts.add("exports", || Ok(exports))?;
        parts.add("reported alone", || Ok(reported_alone))?;
        parts.add("indirect", || Ok(indirect))?;
        parts.add("computed", || Ok(computed))?;
        parts.add("described", || Ok(described))?;
        parts.add("handles", || Ok(handles))?;
        parts.add("redirects", || Ok(redirects))?;
        parts.add("floors", || Ok(floors))?;
        parts.add("homes", || Ok(homes))?;
        parts.add("stand-ins' tables", || Ok(stand_in_tables))?;
        parts.add("typed by", || Ok(typed_by))?;
        parts.add("greater number", || Ok(greater_number))?;
        parts.add("few mounts", || Ok(has_few_mounts))?;
        parts.add("problems", || Ok(problems))?;
        Ok(parts)
    }

    fn add<T: Hash>(&mut self, name: &str, value: impl FnOnce() -> Result<T, String>) -> Result<(), String> {
        let start = Instant::now();
        self.sums.push((name.to_string(), sum(&value()?)));
        self.times.push(start.elapsed().as_millis());
        Ok(())
    }

    fn add_library(&mut self, library: &Library, threads: usize) -> Result<(), String> {
        // antt asks for the identities later, and they follow from the rest.
        let Library {
            name,
            source,
            roots,
            sum_of_roots,
            sees,
            identities: _,
        } = library;
        let around = (name, roots, sum_of_roots, sees);

        match source {
            Source::Files(files) => self.add(&format!("files {name}"), || Ok((around, files))),
            Source::Module(module) => {
                let start = Instant::now();
                let sums = threads::map(&module.definitions, threads, |it: &Definition| sum(it));
                let shown = |(it, sum): (&Definition, String)| {
                    let sum = &sum[..SHOWN.min(sum.len())];
                    format!("{LABEL}   {name} {} {sum}\n", it.name)
                };
                self.definitions.extend(module.definitions.iter().zip(sums).map(shown));
                self.add(&format!("module {name}"), || Ok((around, module)))?;
                if let Some(time) = self.times.last_mut() {
                    *time = start.elapsed().as_millis();
                }
                Ok(())
            }
            Source::Interface => self.add(&format!("interface's {name}"), || Ok(around)),
            Source::Pieces(_) => Err(format!("`{name}` is divided already")),
        }
    }

    fn key(&self) -> String {
        sum(&self.sums)
    }

    fn written(&self) -> String {
        let mut text = format!("{LABEL} key {}\n", self.key());
        for ((name, sum), time) in self.sums.iter().zip(&self.times) {
            text += &format!("{LABEL} {name} {sum} {time} ms\n");
        }
        text + &self.definitions.concat()
    }
}

/// The whole SHA-256. What is hashed says how long each of its parts is, or ends it with a mark.
fn sum(value: &impl Hash) -> String {
    let mut bytes = Bytes::default();
    value.hash(&mut bytes);
    bytes.sha256()
}

/// Of the paths and contents of all that is below a folder.
fn sum_below(folder: &Path, threads: usize) -> Result<String, String> {
    let cannot = |error: std::io::Error| format!("can't read {}: {error}", folder.display());
    let (mut all, mut open) = (Vec::<PathBuf>::new(), vec![folder.to_path_buf()]);
    while let Some(folder) = open.pop() {
        for entry in std::fs::read_dir(&folder).map_err(cannot)? {
            let path = entry.map_err(cannot)?.path();
            open.extend(path.is_dir().then(|| path.clone()));
            all.push(path);
        }
    }
    all.sort();

    let mut contents = Vec::from_iter(all.iter().map(|_| Ok(None)));
    threads::for_each(all.iter().zip(&mut contents), threads, |(path, to)| {
        *to = match path.is_dir() {
            true => Ok(None),
            false => std::fs::read(path).map(|it| Some(Sha256::digest(&it).0)),
        };
    });

    let mut found = Vec::new();
    for (path, contents) in all.iter().zip(contents) {
        let below = path.strip_prefix(folder).unwrap_or(path);
        found.push((below.as_os_str().as_encoded_bytes(), contents.map_err(cannot)?));
    }
    Ok(sum(&found))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::Files;
    use crate::Level;
    use crate::Module;
    use crate::Signature;
    use crate::Term;
    use crate::project;

    fn path(name: &str) -> project::Path {
        project::Path::new(vec![name.to_string()])
    }

    fn files(text: &str, location_id: u32) -> Files {
        let mut files = Files::default();
        files.add("Lib.antt", text, location_id);
        files
    }

    fn module(body: Term, opaque: bool, location_id: u32) -> Module {
        let mut module = Module::default();
        module.set_signature(Signature::above(Level::number(1)));
        module.define("own", Term::Universe(0), body, opaque, location_id);
        module
    }

    fn folder(name: &str, contents: &str) -> PathBuf {
        let folder = std::env::temp_dir().join(format!("handed-over-{}-{name}", std::process::id()));
        std::fs::create_dir_all(folder.join("deep")).unwrap();
        std::fs::write(folder.join("deep/File.antt"), contents).unwrap();
        folder
    }

    /// With one library of files and one generated module.
    fn project() -> Project {
        let mut project = Project::default();
        project.add_files(&path("Written"), files("module Written where", 1));
        project.add_module(&path("Made"), module(Term::Number(1), false, 2));
        project
    }

    fn key_of(edit: impl FnOnce(&mut Project)) -> String {
        let mut project = project();
        edit(&mut project);
        project.share_roots();
        Parts::of(&project, 2, &[]).unwrap().key()
    }

    #[test]
    fn the_same_project_has_the_same_key() {
        assert_eq!(key_of(|_| ()), key_of(|_| ()));
        let (one, other) = (folder("one", "same"), folder("other", "same"));
        assert_eq!(key_of(|it| it.caches.push(one)), key_of(|it| it.caches.push(other)));
    }

    #[test]
    fn every_edit_changes_the_key() {
        type Edit = (&'static str, Box<dyn FnOnce(&mut Project)>);
        fn edit(name: &'static str, edit: impl FnOnce(&mut Project) + 'static) -> Edit {
            (name, Box::new(edit))
        }
        fn made(module: Module) -> impl FnOnce(&mut Project) {
            move |it| {
                let mut project = Project::default();
                project.add_files(&path("Written"), files("module Written where", 1));
                project.add_module(&path("Made"), module);
                *it = project;
            }
        }
        let name = || "Made".to_string();
        let (one, other) = (folder("first", "one"), folder("second", "other"));
        let (read, read_other) = (one.clone(), other.clone());
        let mut opening = module(Term::Number(1), false, 2);
        opening.open(path("Written"));

        let edits = [
            edit("nothing", |_| ()),
            edit("another file", |it| it.add_files(&path("Third"), files("module Third where", 1))),
            edit("another file's text", |it| it.add_files(&path("Third"), files("module Third where ", 1))),
            edit("another file's place", |it| it.add_files(&path("Third"), files("module Third where", 9))),
            edit("another file's name", |it| it.add_files(&path("Fourth"), files("module Third where", 1))),
            edit("a body", made(module(Term::Number(2), false, 2))),
            edit("a body that is opaque", made(module(Term::Number(1), true, 2))),
            edit("a definition's place", made(module(Term::Number(1), false, 3))),
            edit("a module that opens another", made(opening)),
            edit("a folder", move |it| it.folders.push(("Read".to_string(), read))),
            edit("a folder's file", move |it| it.folders.push(("Read".to_string(), read_other))),
            edit("a checked folder", move |it| it.caches.push(one)),
            edit("a checked folder's file", move |it| it.caches.push(other)),
            edit("held texts", |it| it.hold_folder("Read", "Lib.antt", b"text\0")),
            edit("other held texts", |it| it.hold_folder("Read", "Lib.antt", b"texts\0")),
            edit("whole", move |it| it.whole.push(name())),
            edit("axioms", |it| it.accept_axiom("Prim.Axiom.lem")),
            edit("shared", move |it| _ = it.shared.insert(name())),
            edit("passed on", move |it| _ = it.passed_on.insert(name())),
            edit("records", |it| _ = it.records.take_from(b"{}\n")),
            edit("exports", |it| it.export(&path("Made"))),
            edit("reported alone", |it| it.report_alone(&path("Made"))),
            edit("indirect", |it| it.mark_indirect(&path("Made"))),
            edit("computed", |it| it.compute(&path("Made"), "own")),
            edit("described", |it| it.describe(&path("Made"), "own")),
            edit("redirects", |it| it.redirect(path("From"), path("To"))),
            edit("stand-ins' tables", |it| it.stand_in_tables.push(vec![1])),
            edit("typed by", |it| it.type_by(path("Written"), path("Made"), "-type")),
            edit("greater number", |it| it.number_greater_level_by(path("Made"), "own")),
            edit("few mounts", |it| it.has_few_mounts = true),
            edit("problems", |it| it.problems.push("one".to_string())),
        ];

        let mut known = std::collections::BTreeMap::new();
        for (name, edit) in edits {
            if let Some(earlier) = known.insert(key_of(edit), name) {
                panic!("{name} has the key of {earlier}");
            }
        }

        let threads = |count| Parts::of(&project(), count, &[]).unwrap().key();
        assert_ne!(threads(1), threads(2));
        assert!(Parts::of(&project(), 2, &["ANTT_FLIP".to_string()]).is_err());
    }
}
