// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Only checked.sh in a full CI job supplies this directory. Its old/ is read-only in the
//! sandbox. New packets are never offered by their own run. No negative answers travel.

use std::collections::BTreeMap;
use std::env;
use std::fs::{self, File, OpenOptions};
use std::io::{self, Write};
use std::os::unix::fs::PermissionsExt;
use std::path::{Path, PathBuf};

use antt_text::hash::Sha256;

use super::{Leaves, Project, report_of, run};
use crate::interface::Head;
use crate::project::question::{Tree, name, tree};
use crate::report::{Accepted, Report};

fn bad() -> io::Error {
    io::Error::other("invalid AnTT answer")
}

fn require(ok: bool) -> io::Result<()> {
    ok.then_some(()).ok_or_else(bad)
}

fn append(path: &Path, text: &str) -> io::Result<()> {
    OpenOptions::new().append(true).open(path)?.write_all(text.as_bytes())
}

/// Record the entry of the checker itself, independently of which branch claimed a hit.
pub(super) fn entered(trace: Option<(&Path, u64)>) {
    if let Some((step, index)) = trace {
        append(&step.join("asked"), &format!("{index}\n")).unwrap_or_else(fatal);
    }
}

fn fatal<T>(error: io::Error) -> T {
    crate::stacks::end(&format!("recording AnTT answers: {error}"))
}

pub(super) fn check(project: Project, folder: PathBuf, threads: usize) -> Report {
    let Some(step) = env::var_os("RATTLED_ANSWER_STEP") else {
        return report_of(move |stack| run(project, folder, threads, stack, None));
    };
    let root = PathBuf::from(env::var_os("RATTLED_ANSWERS").expect("missing answer root"));
    let limits = env::var("RATTLED_ANSWER_LIMITS").expect("missing limits");
    perform(project, folder, threads, &limits, &root, &PathBuf::from(step)).unwrap_or_else(fatal)
}

fn perform(
    mut project: Project,
    folder: PathBuf,
    threads: usize,
    limits: &str,
    root: &Path,
    step: &Path,
) -> io::Result<Report> {
    require(step.parent() == Some(root.join("trace").as_path()) && !limits.is_empty())?;
    let calls = step.join("calls");
    let index = calls.metadata()?.len();
    append(&calls, "1")?;
    let log = step.join("answers");
    let mode = fs::read_to_string(root.join("mode"))?;
    let exports = matches!(Leaves::of(&project), Leaves::Interface(_));
    let key = match mode.as_str() {
        "observe" => None,
        _ if project.interfaces.iter().any(|(it, _)| !it.verified()) => None,
        "take" | "fill" | "weekly" => name(&project, &folder, threads, limits),
        _ => return Err(bad()),
    };

    if let Some(key) = &key
        && mode == "take"
    {
        // Read and validate the entire packet before changing the output directory.
        let old = root.join("old");
        if let Ok((source, digest, bytes)) = read(&old, key)
            && let Some((answer, modules)) = decode(&bytes, key)
            && (!exports || Head::can_pack(&answer.interface))
        {
            for handle in project.looking_for_damage.drain(..) {
                handle.join().map_err(|_| bad())?;
            }
            require(
                !project.interfaces.iter().any(|(it, _)| it.was_found_damaged()) && project.hashed.intact().is_ok(),
            )?;
            drop(project);
            restore(modules, &folder)?;
            append(&log, &format!("{key} {digest} {source}\n"))?;
            return Ok(Report(Ok(answer)));
        }
    }

    let (cache, trace) = (folder.clone(), step.to_owned());
    let report = report_of(move |stack| run(project, cache, threads, stack, Some((&trace, index))));
    if let (Some(key), Ok(answer)) = (key.as_deref(), &report.0) {
        require(!exports || Head::can_pack(&answer.interface))?;
        let tmp = step.join(format!("writing-{index}"));
        let digest = write(&tmp, key, answer, &folder)?;
        // Two different digests survive as two files. Their accounts fail the last job.
        fs::rename(tmp, root.join("new").join(format!("{key}.{digest}")))?;
        append(&log, &format!("{key} {digest} 0\n"))?;
    } else {
        append(&log, &format!("{} - 0\n", key.as_deref().unwrap_or("-")))?;
    }
    Ok(report)
}

fn read(old: &Path, key: &str) -> io::Result<(u64, String, Vec<u8>)> {
    let (packet, origin) = (old.join(key), old.join(format!("{key}.from")));
    require(
        old.symlink_metadata()?.is_dir()
            && origin.symlink_metadata()?.is_file()
            && packet.symlink_metadata()?.is_file(),
    )?;
    let from = fs::read_to_string(origin)?;
    let (source, digest) = from.split_once(' ').ok_or_else(bad)?;
    let source = source.parse().map_err(|_| bad())?;
    let bytes = fs::read(packet)?;
    require(source != 0 && Sha256::digest(&bytes).to_hex() == digest)?;
    Ok((source, digest.to_owned(), bytes))
}

/// Length-prefixed bytes, including the question and every module. Hash what we intend to
/// publish, not whatever the disk or the service happens to return to us later.
fn write(path: &Path, key: &str, answer: &Accepted, folder: &Path) -> io::Result<String> {
    let mut file = io::BufWriter::new(File::create_new(path)?);
    let mut sha = Sha256::new();
    let mut put = |bytes: &[u8]| -> io::Result<()> {
        let length = (bytes.len() as u64).to_le_bytes();
        sha.update(&length);
        sha.update(bytes);
        file.write_all(&length)?;
        file.write_all(bytes)
    };
    let Accepted {
        computed,
        described,
        interface,
    } = answer;
    put(key.as_bytes())?;
    put(interface)?;
    put(&(computed.len() as u64).to_le_bytes())?;
    for bytes in computed {
        put(bytes)?;
    }
    put(&(described.len() as u64).to_le_bytes())?;
    for text in described {
        put(text.as_bytes())?;
    }
    for (name, (mode, digest)) in tree(folder, false)? {
        put(name.as_bytes())?;
        put(&mode.to_le_bytes())?;
        put(&[u8::from(digest.is_some())])?;
        if let Some(expected) = digest {
            let bytes = fs::read(folder.join(name))?;
            require(Sha256::digest(&bytes).0 == expected)?;
            put(&bytes)?;
        }
    }
    file.flush()?;
    Ok(sha.finish().to_hex())
}

type Modules<'a> = BTreeMap<&'a str, (u32, Option<&'a [u8]>)>;

fn take<'a>(rest: &mut &'a [u8]) -> Option<&'a [u8]> {
    let size = u64::from_le_bytes(rest.split_off(..8)?.try_into().ok()?);
    rest.split_off(..usize::try_from(size).ok()?)
}

fn decode<'a>(mut rest: &'a [u8], key: &str) -> Option<(Accepted, Modules<'a>)> {
    if take(&mut rest)? != key.as_bytes() {
        return None;
    }
    let interface = take(&mut rest)?.to_vec();
    let mut computed = Vec::new();
    for _ in 0..u64::from_le_bytes(take(&mut rest)?.try_into().ok()?) {
        computed.push(take(&mut rest)?.to_vec());
    }
    let mut described = Vec::new();
    for _ in 0..u64::from_le_bytes(take(&mut rest)?.try_into().ok()?) {
        described.push(str::from_utf8(take(&mut rest)?).ok()?.to_string());
    }

    let mut modules = Modules::new();
    while !rest.is_empty() {
        let name = str::from_utf8(take(&mut rest)?).ok()?;
        let mode = u32::from_le_bytes(take(&mut rest)?.try_into().ok()?);
        if mode > 0o777 || name.contains('\0')
            || (!name.is_empty() && name.split('/').any(|part| matches!(part, "" | "." | "..")))
        {
            return None;
        }
        let data = match take(&mut rest)? {
            [0] => None,
            [1] if !name.is_empty() => Some(take(&mut rest)?),
            _ => return None,
        };
        if modules.insert(name, (mode, data)).is_some() {
            return None;
        }
    }
    Some((
        Accepted {
            computed,
            described,
            interface,
        },
        modules,
    ))
}

/// Output starts empty or contains a copy of the base logic or the preceding call's files.
/// Never follow a link or write through a hard link. Failure after the first write fails the action.
fn restore(modules: Modules<'_>, folder: &Path) -> io::Result<()> {
    let initial = tree(folder, false)?;
    require(initial.keys().all(|name| modules.contains_key(name.as_str())))?;
    let mut expected = Tree::new();
    for (name, (mode, data)) in modules {
        let path = folder.join(name);
        let digest = if let Some(bytes) = data {
            if initial.contains_key(name) {
                fs::remove_file(&path)?;
            }
            File::create_new(&path)?.write_all(bytes)?;
            Some(Sha256::digest(bytes).0)
        } else {
            if !initial.contains_key(name) {
                fs::create_dir(&path)?;
            }
            None
        };
        fs::set_permissions(&path, fs::Permissions::from_mode(mode))?;
        expected.insert(name.to_string(), (mode, digest));
    }
    require(tree(folder, false)? == expected)
}

#[cfg(test)]
mod tests;
