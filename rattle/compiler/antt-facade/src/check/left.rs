// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! What checks leave in a cache, which is the one thing that may be removed there.
//!
//! No file says who made it, so each is known by its place and the form of its name, as antt's `Cache` and this crate give them.
//! Whatever else lies there is somebody's own, such as a source beside an output, and so is anything but a file or a folder. antt replaces the folder `carried` whole, and
//! a check that begins again wants an empty cache, so no check uses a folder that has more than these.

use std::fs::File;
use std::io::Error;
use std::io::ErrorKind;
use std::io::Result;
use std::io::Write;
use std::path::Path;
use std::path::PathBuf;
use std::time::UNIX_EPOCH;

use antt_elab::session::Cache;

#[derive(Clone, Copy)]
enum Place {
    Cache,
    /// The second place of a module that has holes.
    WithoutHoles,
    Records,
    Carried,
    /// Of parts that came when their process was killed. Those that went are as [`Place::Carried`].
    Coming,
    /// Of the names that are too long, with how such a file ends.
    Long(&'static [&'static str]),
}

/// Besides the modules: antt's two and this crate's, which have a temporary name until they are whole.
const RENAMED: [&str; 4] = ["judged", "judged-with-holes", "filed-modules", "link-records"];

/// This crate's others and the compiler's, which never have such a name. A step may begin over the logic step's folder. The mark
/// of a fault is in neither list, since no check may begin over it, nor remove it.
const NAMED: [&str; 4] = ["begun", "libraries", ".rattled-files", super::no_files::MARK];

impl Place {
    fn endings(self) -> &'static [&'static str] {
        match self {
            Place::Cache | Place::WithoutHoles => &[".oantt"],
            Place::Records => &[".decls.oantt"],
            Place::Carried => &[".oantt", ".rests"],
            Place::Coming => &[],
            Place::Long(endings) => endings,
        }
    }

    fn folder(self, name: &str) -> Option<Place> {
        match (self, name) {
            (Place::Cache | Place::Coming, "carried") => Some(Place::Carried),
            (Place::Cache, "records") => Some(Place::Records),
            (Place::Cache, "without-holes") => Some(Place::WithoutHoles),
            (Place::Coming | Place::Long(_), _) => None,
            (_, "long") => Some(Place::Long(self.endings())),
            (Place::Cache, _) if name.strip_prefix("run-").is_some_and(is_number) => Some(Place::Cache),
            (Place::Cache, _) => match before_numbers(name)? {
                "carried.new" => Some(Place::Coming),
                "carried.old" => Some(Place::Carried),
                _ => None,
            },
            _ => None,
        }
    }

    fn has_file(self, name: &str) -> bool {
        // The logic step writes its two files here, and has its own form for what it has yet to rename.
        if matches!(self, Place::Cache) && (NAMED.contains(&name) || matches!(before_partial(name), Some("begun" | "libraries"))) {
            return true;
        }
        // A process that was killed can leave what it had yet to rename.
        let name = before_numbers(name).and_then(|it| it.strip_suffix(".tmp")).unwrap_or(name);
        let mut stems = self.endings().iter().filter_map(|it| name.strip_suffix(it));
        match self {
            Place::Cache if RENAMED.contains(&name) => true,
            Place::Records if name == "built-in" => true,
            Place::Carried if name == "sum" => true,
            Place::Long(_) => stems.any(|it| it.len() == 64 && is_hex(it)),
            _ => stems.any(|it| (1..=Cache::LONGEST_NAME_SPELLED).contains(&it.len())),
        }
    }
}

/// What a process's number and a time in hex follow.
fn before_numbers(name: &str) -> Option<&str> {
    let (rest, time) = name.rsplit_once('.')?;
    let (rest, process) = rest.rsplit_once('.')?;
    let is_time = u128::from_str_radix(time, 16).is_ok_and(|it| format!("{it:x}") == time);
    (is_time && is_number(process)).then_some(rest)
}

/// What the compiler puts a number and this ending after.
fn before_partial(name: &str) -> Option<&str> {
    let (rest, number) = name.strip_suffix(".partial")?.rsplit_once('.')?;
    is_number(number).then_some(rest)
}

/// Whether it is a number as all three writers write one: with no zero or sign before it, and below the one where they end.
fn is_number(text: &str) -> bool {
    text.parse().is_ok_and(|it: u32| it < u32::MAX && it.to_string() == text)
}

fn is_hex(text: &str) -> bool {
    text.bytes().all(|it| matches!(it, b'0'..=b'9' | b'a'..=b'f'))
}

/// Lists what lies in a cache, each folder before what it has, and whether it is a folder. Fails at anything that no check
/// leaves there.
pub(super) fn in_cache(cache: &Path) -> Result<Vec<(PathBuf, bool)>> {
    let mut all = Vec::new();
    let mut open = vec![(cache.to_path_buf(), Place::Cache)];
    while let Some((folder, place)) = open.pop() {
        let entries = match folder.read_dir() {
            Err(error) if error.kind() == ErrorKind::NotFound => continue,
            entries => entries?,
        };
        for entry in entries {
            let entry = entry?;
            let (path, kind, name) = (entry.path(), entry.file_type()?, entry.file_name());
            let name = name.to_str().unwrap_or_default();
            let inside = if kind.is_dir() { place.folder(name) } else { None };
            if inside.is_none() && !(kind.is_file() && place.has_file(name)) {
                return Err(Error::other(format!("no check left {} there", path.display())));
            }
            open.extend(inside.map(|it| (path.clone(), it)));
            all.push((path, kind.is_dir()));
        }
    }
    Ok(all)
}

/// Removes that and nothing else, unless antt had a fault there. A file that comes meanwhile stays, and so does its folder.
pub(super) fn remove_from(cache: &Path) -> Result<()> {
    match cache.symlink_metadata() {
        Err(error) if error.kind() == ErrorKind::NotFound => return Ok(()),
        Err(error) => return Err(error),
        Ok(found) if !found.is_dir() => return Err(ErrorKind::NotADirectory.into()),
        Ok(_) => {}
    }
    if cache.join(super::FAULT).try_exists()? {
        return Ok(());
    }
    for (path, is_folder) in in_cache(cache)?.into_iter().rev() {
        match is_folder {
            true => std::fs::remove_dir(path)?,
            false => std::fs::remove_file(path)?,
        }
    }
    Ok(())
}

/// Marks that antt had a fault there, in one step. So a check that is killed leaves the mark or no trace of it, and never one
/// under another name, which the next check wouldn't know. Whatever has the name already keeps that one out as well, also a
/// link, which this doesn't follow.
pub(super) fn mark_fault(cache: &Path) -> Result<()> {
    match File::create_new(cache.join(super::FAULT)) {
        Err(error) if error.kind() != ErrorKind::AlreadyExists => Err(error),
        _ => Ok(()),
    }
}

/// Writes one of this crate's files there. It gets its name in one step, so no link and no other name of an old file leads the
/// bytes elsewhere. Until then it is called as antt calls its own.
pub(super) fn put(path: &Path, bytes: &[u8]) -> Result<()> {
    let time = UNIX_EPOCH.elapsed().map_or(0, |it| it.as_nanos());
    let mut new = path.as_os_str().to_owned();
    new.push(format!(".tmp.{}.{time:x}", std::process::id()));
    let mut file = File::create_new(&new)?;
    let outcome = file.write_all(bytes).and_then(|()| std::fs::rename(&new, path));
    if outcome.is_err() {
        _ = std::fs::remove_file(new);
    }
    outcome
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::check::Run;
    use crate::check::finish;
    use crate::check::report_of;
    use antt_elab::report::Caught;
    use antt_elab::report::CaughtDuring;
    use antt_elab::session::FileBelow;

    fn found(cache: &Path, file: &Path) -> Result<Vec<(PathBuf, bool)>> {
        _ = std::fs::remove_dir_all(cache);
        std::fs::create_dir_all(file.parent().unwrap()).unwrap();
        std::fs::write(file, []).unwrap();
        in_cache(cache)
    }

    /// Asks antt itself for its places, so that this fails if one of them moves.
    #[test]
    fn every_place_of_antts_is_known() {
        let dir = std::env::temp_dir().join(format!("antt-facade-{}-places", std::process::id()));
        let cache = Cache { dir: dir.clone(), threads: 0 };
        let mut files = vec![cache.judged_path(), cache.judged_with_holes_path(), dir.join("records/built-in")];
        // The last two are just short enough and just too long to be spelled out.
        for name in ["Own", "Rattle-app-crate.proofs.Inner'.α?", &"Long.".repeat(60), &"é".repeat(64), &"L".repeat(129)] {
            files.extend([cache.path_of(name), cache.records_path_of(name)]);
            let below = [FileBelow::Checked(name), FileBelow::Records(name), FileBelow::Part(name), FileBelow::Rests(name)];
            files.extend(below.map(|it| it.place_in(&dir)));
        }
        files.push(FileBelow::Sum.place_in(&dir));
        files.extend(cache.folders().map(|it| it.join(format!("{}.oantt", "0a".repeat(32)))).into_iter().filter(|it| {
            !it.starts_with(dir.join("records"))
        }));

        for file in &files {
            let inside = file.strip_prefix(&dir).unwrap();
            let temporary = PathBuf::from(format!("{}.tmp.4711.18a3f", inside.display()));
            for inside in [inside, &temporary, &Path::new("run-12").join(inside)] {
                let all = found(&dir, &dir.join(inside)).unwrap_or_else(|error| panic!("{error}"));
                assert_eq!(all.len(), inside.components().count());
                remove_from(&dir).unwrap();
                assert_eq!(dir.read_dir().unwrap().count(), 0);
            }
        }
        let last = format!("run-4294967294/carried.old.4294967294.{}", "f".repeat(32));
        for folder in ["run-0/carried", "carried.old.0.0", "carried.old.4711.18a3f", "carried.new.4711.18a3f/carried", &last] {
            assert!(found(&dir, &dir.join(folder).join("Own.rests")).is_ok());
        }
        // From the logic step, also one that was killed, and from this crate.
        let marks = ["begun", "libraries", "begun.0.partial", "libraries.12.partial", "no-module-files", ".rattled-files"];
        for file in marks.into_iter().chain(["link-records", "filed-modules", "filed-modules.tmp.4711.18a3f"]) {
            assert!(found(&dir, &dir.join(file)).is_ok());
        }
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn what_a_link_leads_to_is_never_written() {
        let dir = std::env::temp_dir().join(format!("antt-facade-{}-put", std::process::id()));
        _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir(&dir).unwrap();
        let (notes, file) = (dir.join("notes"), dir.join("link-records"));
        std::fs::write(&notes, "mine").unwrap();
        let links: [fn(&Path, &Path) -> Result<()>; 2] =
            [|from, to| std::fs::hard_link(from, to), |from, to| std::os::unix::fs::symlink(from, to)];
        for link in links {
            link(&notes, &file).unwrap();
            put(&file, b"new").unwrap();
            assert_eq!(std::fs::read(&notes).unwrap(), b"mine");
            assert_eq!(std::fs::read(&file).unwrap(), b"new");
            std::fs::remove_file(&file).unwrap();
        }
        // If it can't get its name, nothing is left of it.
        std::fs::create_dir(&file).unwrap();
        assert!(put(&file, b"new").is_err());
        assert_eq!(dir.read_dir().unwrap().count(), 2);
        std::fs::remove_dir_all(dir).unwrap();
    }

    /// A check in which antt has a fault of its own, as far as the facade can tell, and after which `then` happens to its cache.
    fn message_after_a_fault(cache: &Path, then: fn(&Path)) -> String {
        _ = std::fs::remove_dir_all(cache);
        let (mut project, mut own) = (crate::Project::default(), crate::Path::default());
        own.push("Own");
        project.add_module(&own, crate::Module::default());
        let cache = cache.to_path_buf();
        let report = report_of(move |stack| {
            let mut run = Run::new(project, cache.clone(), 1, stack)?;
            let begun = run.begin()?;
            let mut attempt = run.end(begun)?;
            let (declaration, what) = ("it".to_string(), "planted".to_string());
            let fault = Caught { declaration, during: CaughtDuring::ItsOwnRun, what };
            attempt.checked.0.as_mut().unwrap().modules[0].caught.push(fault);
            then(&cache);
            let attempt = run.noted(attempt)?;
            finish(run, attempt)
        });
        assert!(!report.is_accepted());
        report.error(0).message().to_string()
    }

    #[test]
    fn a_fault_keeps_every_later_check_out() {
        let cache = std::env::temp_dir().join(format!("antt-facade-{}-marked", std::process::id()));
        let mark = |it: &Path| it.join("fault");
        let before: [fn(&Path); 4] = [
            |_| {},
            |it| std::fs::write(it.join("fault"), "mine").unwrap(),
            |it| std::os::unix::fs::symlink("nothing", it.join("fault")).unwrap(),
            |it| std::fs::create_dir(it.join("fault")).unwrap(),
        ];
        for then in before {
            let message = message_after_a_fault(&cache, then);
            assert!(message.contains("a fault of its own at `it` in `Own`: planted"), "{message}");
            assert!(mark(&cache).symlink_metadata().is_ok() && !cache.join("nothing").exists());
            let report = crate::check(crate::Project::default(), cache.to_str().unwrap(), 1);
            assert!(!report.is_accepted() && report.error(0).message().contains(cache.to_str().unwrap()));
            _ = remove_from(&cache);
            assert!(mark(&cache).symlink_metadata().is_ok() && in_cache(&cache).is_err());
        }
        // Here nothing can tell the next one, so this one has to.
        let message = message_after_a_fault(&cache, |it| std::fs::remove_dir_all(it).unwrap());
        assert!(message.contains("can't be marked for it: No such file or directory"), "{message}");
    }

    /// The process that marks is this test once more. In one of two rounds or so, the kill comes while a mark is being made.
    #[test]
    fn a_kill_leaves_the_mark_of_a_fault_or_nothing() {
        let dir = std::env::temp_dir().join(format!("antt-facade-{}-killed", std::process::id()));
        if let Some(folder) = std::env::var_os("MARKS") {
            for number in 0.. {
                let cache = Path::new(&folder).join(number.to_string());
                std::fs::create_dir(&cache).unwrap();
                mark_fault(&cache).unwrap();
            }
        }
        for round in 0..40 {
            let folder = dir.join(round.to_string());
            std::fs::create_dir_all(&folder).unwrap();
            let mut command = std::process::Command::new(std::env::current_exe().unwrap());
            command.args(["--exact", "check::left::tests::a_kill_leaves_the_mark_of_a_fault_or_nothing"]);
            let mut marks = command.env("MARKS", &folder).stdout(std::process::Stdio::null()).spawn().unwrap();
            while !folder.join("20/fault").exists() {
                assert!(marks.try_wait().unwrap().is_none(), "it ended by itself");
                std::thread::yield_now();
            }
            marks.kill().unwrap();
            marks.wait().unwrap();
            for cache in folder.read_dir().unwrap() {
                let names = cache.unwrap().path().read_dir().unwrap().map(|it| it.unwrap().file_name());
                assert!(names.into_iter().all(|it| it == "fault"), "round {round}");
            }
        }
        std::fs::remove_dir_all(dir).unwrap();
    }

    /// antt would wait for ever for what such a file has.
    #[test]
    fn a_pipe_is_nothing_that_a_check_leaves() {
        let dir = std::env::temp_dir().join(format!("antt-facade-{}-pipe", std::process::id()));
        _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir(&dir).unwrap();
        for name in ["Own.oantt", "judged", "begun"] {
            let pipe = dir.join(name);
            assert!(std::process::Command::new("mkfifo").arg(&pipe).status().unwrap().success());
            assert!(in_cache(&dir).is_err() && remove_from(&dir).is_err() && pipe.symlink_metadata().is_ok(), "{name}");
            std::fs::remove_file(pipe).unwrap();
        }
        std::fs::remove_dir(dir).unwrap();
    }

    #[test]
    fn what_is_somebodys_own_stays() {
        let dir = std::env::temp_dir().join(format!("antt-facade-{}-own", std::process::id()));
        let later = format!("Own.oantt.tmp.4711.1{}", "0".repeat(32)); // one digit more than a time has
        let others = [
            "source.rt", "notes", ".oantt", "Own.oantt.old", "Own.oantt.tmp.x.18a3f", "judged.txt", "sum", "carried.new.1.a/Own.oantt",
            "carried/source.rt", "carried/judged", "records/Own.oantt", "records/sum", "long/Own.oantt", "long/long/Own.oantt",
            "begun.partial", "begun.x.partial", "notes.0.partial", "Own.oantt.0.partial", "carried/begun.0.partial",
            "run-/Own.oantt", "run-0/source.rt", "src/Own.oantt", "carried.old.x.1/Own.oantt", "without-holes/notes",
            "run-0001/Own.oantt", "run-00/Own.oantt", "run-+1/Own.oantt", "run-4294967295/Own.oantt", "run-4294967296/Own.oantt",
            "begun.00.partial", "begun.4294967295.partial", "Own.oantt.tmp.04711.18a3f", "Own.oantt.tmp.4711.018a3f",
            "Own.oantt.tmp.4294967296.18a3f", "carried.old.4711.+18a3f/Own.oantt", &later,
            "run-0/fault", "fault.tmp.4711.18a3f", "begun.tmp.4711.18a3f", "libraries.tmp.4711.18a3f",
            "no-module-files.tmp.4711.18a3f", ".rattled-files.tmp.4711.18a3f",
            // A Mac takes such a folder for antt's own, and antt would replace it.
            "Carried/Own.oantt", "Carried.old.4711.18a3f/Own.oantt", "Records/Own.decls.oantt", "Without-Holes/Own.oantt",
            "Run-0/Own.oantt", "Long/Own.oantt", "JUDGED", "Begun", "Own.OANTT", "Own.oantt.tmp.4711.18A3F", "carried/SUM",
        ];
        // antt puts a module with such a name into `long`, under a name made from that.
        let long = ["", "records/", "without-holes/", "carried/"].map(|it| {
            let ending = if it == "records/" { ".decls.oantt" } else { ".oantt" };
            format!("{it}{}{ending}", "L".repeat(129))
        });
        let wide = format!("{}.oantt.tmp.4711.18a3f", "é".repeat(65));
        let digest = format!("long/{}.oantt", "0A".repeat(32));
        let all = Vec::from_iter(others.into_iter().chain(long.iter().map(String::as_str)).chain([&*wide, &*digest]));
        let taken = Vec::from_iter(all.iter().filter(|it| found(&dir, &dir.join(it)).is_ok()));
        assert!(taken.is_empty(), "{taken:?}");
        for name in all {
            let file = dir.join(name);
            let error = found(&dir, &file).expect_err(name).to_string();
            assert!(error.contains(dir.to_str().unwrap()), "{error}");
            std::fs::write(dir.join("Own.oantt"), []).unwrap();
            assert!(remove_from(&dir).is_err() && file.exists() && dir.join("Own.oantt").exists(), "{name}");
        }

        // A link may lead to a source, whatever its name is.
        _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        for (name, to) in [("Own.oantt", "../source.rt"), ("carried", "..")] {
            std::os::unix::fs::symlink(to, dir.join(name)).unwrap();
            assert!(in_cache(&dir).is_err());
            std::fs::remove_file(dir.join(name)).unwrap();
        }
        assert!(in_cache(&dir).unwrap().is_empty());
        std::fs::remove_dir(&dir).unwrap();
        assert!(in_cache(&dir).unwrap().is_empty());
    }
}
