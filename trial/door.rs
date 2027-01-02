// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
//! Only compiled into the private copies in this trial. One producer, one reader, one independent control.
//! The producer is a completed, successful build on the same host. No external answers or exported packets.

use std::collections::BTreeMap;
use std::fs;
use std::io;
use std::os::unix::fs::PermissionsExt;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};

use super::bytes::{AsBytes, Reader, Writer};
use super::{Leaves, Own, Project, Question, Sha256, both, kernel_id, sum};
use crate::report::{Accepted, Report};

type Tree = BTreeMap<PathBuf, (u32, Option<String>)>;
fn bad() -> io::Error {
    io::Error::other("damaged trial packet")
}

// Capture modes, empty directories, and a SHA-256 for each file. Verify from the destination as well.
fn tree(root: &Path, copy: Option<&Path>) -> io::Result<Tree> {
    let mut found = Tree::new();
    if root.is_symlink() { return Err(bad()); }
    if !root.try_exists()? {
        return Ok(found);
    }
    let mut open = vec![PathBuf::new()];
    while let Some(place) = open.pop() {
        let path = root.join(&place);
        let meta = path.symlink_metadata()?;
        let digest = if meta.is_dir() {
            for item in path.read_dir()? {
                open.push(place.join(item?.file_name()));
            }
            None
        } else if meta.is_file() {
            Some(Sha256::digest(&fs::read(&path)?).to_hex())
        } else {
            return Err(bad());
        };
        if let Some(target) = copy {
            let out = target.join(&place);
            if out.is_symlink() {
                return Err(bad());
            }
            if meta.is_dir() {
                fs::create_dir_all(&out)?;
            } else {
                fs::copy(&path, &out)?;
            }
            fs::set_permissions(out, meta.permissions())?;
        }
        found.insert(place, (meta.permissions().mode(), digest));
    }
    Ok(found)
}

// The trial requires identical incoming records too. Thus it can carry the entire Accepted value,
// with no rewriting of a supplier's records. The Rattle header is made by the consumer as usual.
fn encode(answer: &Accepted) -> Vec<u8> {
    let Accepted { computed, described, interface } = answer;
    let mut to = Writer::default();
    computed.write(&mut to);
    described.write(&mut to);
    to.bytes.extend_from_slice(interface);
    to.bytes
}

fn decode(bytes: &[u8]) -> io::Result<Report> {
    let mut from = Reader::new(bytes, Vec::new());
    let computed = AsBytes::read(&mut from).ok_or_else(bad)?;
    let described = AsBytes::read(&mut from).ok_or_else(bad)?;
    let answer = Accepted { computed, described, interface: from.rest.to_vec() };
    if encode(&answer) != bytes {
        return Err(bad());
    }
    Ok(Report(Ok(answer)))
}

fn restore(packet: &Path, folder: &Path, expected: &str) -> io::Result<Report> {
    let files = packet.join("files");
    let answer = packet.join("answer");
    if !packet.symlink_metadata()?.is_dir() || !answer.symlink_metadata()?.is_file() {
        return Err(bad());
    }
    let bytes = fs::read(answer)?;
    let saved = tree(&files, None)?;
    if seal(&bytes, &saved) != expected {
        return Err(bad());
    }
    let report = decode(&bytes)?;
    if tree(&files, Some(folder))? != saved || tree(folder, None)? != saved {
        return Err(bad());
    }
    Ok(report)
}

fn seal(answer: &[u8], files: &Tree) -> String {
    format!("{} {}", Sha256::digest(answer).to_hex(), sum::sum(files).to_hex())
}

static NEXT: AtomicUsize = AtomicUsize::new(0);
static CALLS: AtomicUsize = AtomicUsize::new(0);

// Count at the entry of check::run, separately from the decision to take an answer.
pub(in crate::check) fn entered() {
    CALLS.fetch_add(1, Ordering::SeqCst);
}

pub(in crate::check) fn run(project: Project, folder: PathBuf, threads: usize) -> Report {
    let stage = std::env::var_os("RATTLED_TRIAL_STAGE").unwrap();
    let output = std::env::var("RATTLED_TRIAL_OUTPUT").unwrap();
    let number = NEXT.fetch_add(1, Ordering::Relaxed);
    let slot = PathBuf::from(output).join(number.to_string());
    let limits = std::env::var("RATTLED_TRIAL_LIMITS").unwrap();
    check(project, &folder, threads, Path::new(&stage), &slot, &limits)
        .unwrap_or_else(|why| crate::stacks::end(&format!("answer trial in {}: {why}", slot.display())))
}

fn check(mut project: Project, folder: &Path, threads: usize, stage: &Path, slot: &Path, limits: &str) -> io::Result<Report> {
    let row = stage.join("events").join(slot);
    fs::create_dir_all(row.parent().unwrap())?;
    fs::create_dir(&row)?; // a second execution of the same action is an error
    let own = Own::of(folder, &Leaves::of(&project))?;
    let parts = Question::of(&project, &own);
    let unnamed = match &parts {
        Ok((q, _)) => q.unnamed.clone(),
        Err(why) => Some(why.clone()),
    };
    let key = if let Ok((q, places)) = parts {
        for cache in places.lists.iter().flatten() {
            cache.check_files_for_trial()?;
        }
        let name = q.name.to_hex();
        let mark = format!("{}\n{}\n{}\n{}", name, q.sums, q.wire, kernel_id());
        fs::write(row.join("question"), mark)?;
        Some(q.name)
    } else {
        None
    };
    if let Some(why) = &unnamed {
        fs::write(row.join("unnamed"), why)?;
    }
    let name = key.filter(|_| unnamed.is_none());
    let records = sum::sum(&project.records).to_hex();
    let initial = sum::sum(&tree(folder, None)?).to_hex();
    let guard = format!("threads={threads} limits={limits} records={records} initial={initial}");
    fs::write(row.join("guard"), &guard)?;
    let prior = stage.parent().unwrap().join("fill/events").join(slot);
    let taking = stage.ends_with("take") && name.is_some() && prior.join("packet").try_exists()?
        && fs::read(prior.join("question"))? == fs::read(row.join("question"))?
        && fs::read_to_string(prior.join("guard"))? == guard;

    let before = CALLS.load(Ordering::SeqCst);
    let report = if taking {
        for handle in project.looking_for_damage.drain(..) {
            handle.join().map_err(|_| bad())?;
        }
        if project.interfaces.iter().any(|(it, _)| it.was_found_damaged()) || project.hashed.intact().is_err() {
            return Err(bad());
        }
        drop(project);
        let expected = fs::read_to_string(prior.join("answer"))?;
        restore(&prior.join("packet"), folder, &expected)?
    } else {
        both::ask(project, folder, threads)
    };

    let calls = CALLS.load(Ordering::SeqCst) - before;
    if calls != 0 {
        fs::write(row.join("asked"), calls.to_string())?;
    }
    if calls != usize::from(!taking) {
        return Err(bad());
    }

    own.then(folder, name.filter(|_| report.is_accepted()));
    let Ok(accepted) = &report.0 else {
        fs::write(row.join("status"), "refused")?;
        return Ok(report);
    };
    let bytes = encode(accepted);
    let saved = tree(folder, None)?;
    let digest = seal(&bytes, &saved);
    if stage.ends_with("fill") && name.is_some() {
        let packet = row.join("packet");
        fs::create_dir(&packet)?;
        fs::write(packet.join("answer"), &bytes)?;
        if tree(folder, Some(&packet.join("files")))? != saved || tree(&packet.join("files"), None)? != saved {
            return Err(bad());
        }
    }
    fs::write(row.join("answer"), digest)?;
    fs::write(row.join("status"), if taking { "taken" } else { "fresh" })?;
    Ok(report)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::check::question::tests::{Build, IS_SMALL};

    #[test]
    fn verify_the_same_share_list_as_the_writer() {
        use crate::floors::Floors;
        use crate::interface::{Head, Part, encode_interface};
        use crate::shares::SHARE;
        for length in [0, 1, SHARE + 1] {
            let parts = BTreeMap::from([("Low".to_string(), Part::Written(vec![7; length]))]);
            let floors = Floors::decode("2 1 7 2 m item Low\n").unwrap();
            let mut data = encode_interface(parts, (&floors, ""), |_| vec![]);
            assert!(Head::read(&data.as_slice(), None).is_some());
            if length > 0 {
                let last = data.len() - 33;
                data[last] ^= 1;
                assert!(Head::read(&data.as_slice(), None).is_none());
            }
        }
    }

    #[test]
    fn a_separate_build_reads_the_packet_and_a_changed_module_is_refused() {
        let b = Build::new("trial_answers");
        b.set_limit(1);
        b.check_logic("logic");
        let slot = Path::new("target.theorem/0");
        let run = |pass: &str| {
            let stage = b.place(pass);
            let project = b.over("logic", IS_SMALL);
            let report = check(project, &stage.join("out"), 2, &stage, slot, "standard").unwrap();
            assert!(report.is_accepted(), "{:?}", report.error(0));
            report.interface().to_vec()
        };
        let given = run("fill");
        let answer = run("take");
        assert_eq!(given, answer);
        assert_eq!(answer, run("fresh"));
        assert_eq!(b.files_in("take/out"), b.files_in("fresh/out"));
        let taken = b.place("take/events").join(slot);
        assert_eq!(fs::read_to_string(taken.join("status")).unwrap(), "taken");
        assert!(!taken.join("asked").exists());
        let fill = b.place("fill/events").join(slot);
        let packet = fill.join("packet");
        let seal = fs::read_to_string(fill.join("answer")).unwrap();
        let files = tree(&packet.join("files"), None).unwrap();
        let module = files.keys().find(|it| it.extension().is_some_and(|x| x == "oantt")).unwrap();
        fs::write(packet.join("files").join(module), b"changed").unwrap();
        assert!(restore(&packet, &b.place("bad"), &seal).is_err());
        assert!(!b.place("bad").exists());
        fs::remove_dir_all(b.place("")).unwrap();
    }
}
