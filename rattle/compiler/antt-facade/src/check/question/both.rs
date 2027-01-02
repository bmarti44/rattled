// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Asks antt a check's question both ways and compares all that comes back: the report, and each file that antt leaves.
//!
//! One way is every check's way so far, with the project as the host finished it. The other goes through the question's bytes,
//! and reads a checked folder by its list. The host always gets the first one's report. If the two differ, the process ends, so no
//! second attempt can hide that. Where they can't be compared, only the mark says so.
//!
//! Both share the process. antt and its kernels keep some tables for as long as it lives, and the first way could leave something
//! there that the second one needs. So half of the questions go through the bytes first, and the other half on the other turn.

use std::array::from_fn;
use std::collections::BTreeSet;
use std::ffi::OsStr;
use std::fmt::Display;
use std::io;
use std::path::Path;
use std::path::PathBuf;
use std::sync::Arc;
use std::time::Instant;

use antt_text::hash::Digest;

use crate::check::Leaves;
use crate::check::question::Places;
use crate::check::question::Question;
use crate::check::question::answer;
use crate::check::question::folder::Folder;
use crate::check::question::marks;
use crate::check::question::marks::Mark;
use crate::check::question::own::Own;
use crate::check::question::own::files_below;
use crate::check::question::sum::sum;
use crate::check::report_of;
use crate::check::run;
use crate::interface::Interface;
use crate::project::DAMAGED;
use crate::project::Project;
use crate::report::Accepted;
use crate::report::Report;

/// The variable that turns this on. All that it can add to a check is work, and an end if the two ways differ.
const TURN: &str = "RATTLED_BOTH_WAYS";

/// Which half of the questions goes through the bytes first.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(in crate::check) enum Turn {
    Even,
    Odd,
}

pub(in crate::check) fn turn() -> Option<Turn> {
    turn_in(&std::env::var_os(TURN)?)
}

/// Bazel's rules let through only 0 and 1. Whatever else is there by accident means the first of them.
fn turn_in(given: &OsStr) -> Option<Turn> {
    match given.as_encoded_bytes() {
        [] => None,
        [b'1'] => Some(Turn::Odd),
        _ => Some(Turn::Even),
    }
}

/// Whether each check of this process goes both ways.
pub(crate) fn is_on() -> bool {
    turn().is_some()
}

impl Turn {
    fn has_first(self, question: &Question) -> bool {
        (question.name.0[0] % 2 == 1) == (self == Turn::Odd)
    }
}

pub(in crate::check) fn check(project: Project, folder: PathBuf, threads: usize, turn: Turn) -> Report {
    let asked = both_ways(project, &folder, threads, marks::folder().as_deref(), |it| turn.has_first(it));
    asked.unwrap_or_else(|why| crate::stacks::end(&why))
}

/// The error is that the two differ, or that no mark can be left in `marks`.
pub(super) fn both_ways(
    project: Project,
    folder: &Path,
    threads: usize,
    marks: Option<&Path>,
    by_bytes_first: impl Fn(&Question) -> bool,
) -> Result<Report, String> {
    let (began, before) = (Instant::now(), held("before"));
    let own = Own::of(folder, &Leaves::of(&project)).unwrap_or(Own::Unknown);
    let parts = Question::of(&project, &own);
    let parts = parts.and_then(|it| Ok((it, copy_of(folder).map_err(cannot("copy", folder))?)));

    let place = folder.display().to_string();
    let ((question, places), second) = match parts {
        Ok(parts) => parts,
        Err(why) => {
            let mark = Mark::begin(marks, None, &[place, "today".to_string(), format!("why {why}")]).map_err(no_mark)?;
            let report = ask(project, folder, threads);
            own.then(folder, None);
            mark.end(&[]).map_err(no_mark)?;
            return Ok(report);
        }
    };

    let name = question.unnamed.is_none().then_some(question.name);
    let by_bytes_first = by_bytes_first(&question);
    let order = if by_bytes_first { "both, by the bytes first" } else { "both, by the bytes last" };
    let mut lines = vec![place, order.to_string()];
    lines.extend(question.unnamed.iter().map(|it| format!("unnamed {it}")));
    let mark = Mark::begin(marks, name, &lines).map_err(no_mark)?;

    let mut lines = vec![took("question", began), format!("bytes {}", question.bytes.len()), question.sums.to_string()];
    lines.extend(before.into_iter().chain(held("question")));
    let report = match compared(project, (question, places), (folder, &second), threads, by_bytes_first, &mut lines) {
        Ok(report) => report,
        Err(Fault { why, reports }) => {
            lines.push(format!("fault {why}"));
            let kept = mark.place_to_keep().and_then(|it| it.map(|it| keep(&it, &reports, [folder, &second]).map(|()| it)).transpose());
            lines.extend(kept.as_ref().err().map(|error| format!("unkept {error}")));
            mark.end(&lines).map_err(no_mark)?;
            return Err(format!("{why} (see {})", kept.ok().flatten().unwrap_or(second).display()));
        }
    };
    if let Err(error) = std::fs::remove_dir_all(&second) {
        lines.push(format!("left {}: {error}", second.display()));
    }
    own.then(folder, name.filter(|_| report.is_accepted()));
    mark.end(&lines).map_err(no_mark)?;
    Ok(report)
}

/// The two ways differ, or one of them gave no answer.
pub(super) struct Fault {
    pub(super) why: String,
    /// The usual one and the other, if both are there.
    reports: Option<[Report; 2]>,
}

impl From<String> for Fault {
    fn from(why: String) -> Fault {
        Fault { why, reports: None }
    }
}

/// `question` should be the project's, and `second` a copy of `folder`. It adds to `lines` what each way took, for the mark.
/// Some questions have over a gigabyte, so nothing of one way stays longer than the other needs it.
pub(super) fn compared(
    project: Project,
    (question, places): (Question, Places),
    (folder, second): (&Path, &Path),
    threads: usize,
    by_bytes_first: bool,
    lines: &mut Vec<String>,
) -> Result<Report, Fault> {
    let interfaces = places.interfaces.clone();
    let lists = Vec::from_iter(places.lists.iter().flatten().cloned());
    let (others, rest) = (places.records.clone().unwrap_or_default(), question.sums.but(&["texts", "caches"]));
    let mut today = |project| {
        let (began, before) = (Instant::now(), spent_on(&interfaces));
        let report = ask(project, folder, threads);
        lines.extend([took("today", began)].into_iter().chain(held("today")));
        lines.extend(reading("today", &interfaces, before));
        report
    };
    let mut by_bytes = Vec::new();
    let mut other = |(question, places): (Question, Places)| {
        let began = Instant::now();
        let project = question.project(places)?;
        drop(question);
        by_bytes.extend([took("project", began)].into_iter().chain(held("project")));
        let (began, before) = (Instant::now(), spent_on(&interfaces));
        let report = ask(project, second, threads);
        by_bytes.extend([took("by-bytes", began)].into_iter().chain(held("by-bytes")));
        by_bytes.extend(reading("by-bytes", &interfaces, before));
        Ok::<_, String>(report)
    };
    let (report, other) = match by_bytes_first {
        true => {
            let other = other((question, places))?;
            (today(project), other)
        }
        false => (today(project), other((question, places))?),
    };
    lines.extend(by_bytes);
    // Their threads began when the host named the interfaces, and today's way has waited for them.
    lines.extend(looking(&interfaces));
    lines.extend(lists.iter().map(|it| it.compared()));
    lines.extend(opened(rest, &lists));

    // Only today's way waits for whoever looks for damage.
    if interfaces.iter().any(|it| it.was_found_damaged()) {
        lines.push(format!("uncompared {DAMAGED}"));
        return if report.is_accepted() { Err(format!("antt accepts, and then {DAMAGED}").into()) } else { Ok(report) };
    }
    let found = match difference(&report, &other, (folder, second)) {
        None => answer::compared(folder, second),
        Some(found) => Ok(Err(found)),
    };
    match found {
        Ok(Ok(files)) => lines.push(answer::said(&report, &others, folder, files)),
        Ok(Err(found)) => {
            return Err(Fault {
                why: format!("antt answers a check and the bytes of its question differently: {found}"),
                reports: Some([report, other]),
            });
        }
        Err(error) => lines.push(format!("uncompared {}", cannot("compare", second)(error))),
    }
    Ok(report)
}

/// A sum over the question, but of the logic only over the checked files that antt asked for. If two steps have the same, they may
/// ask the same but for parts of the logic that neither looks at.
///
/// This is only a report. It says nothing about a module that antt looked for among the sources and didn't find, or about a file
/// that another version of antt would open. So nobody may make it a key, or a part of one, before that question is answered.
fn opened(rest: Digest, lists: &[Arc<Folder>]) -> Option<String> {
    let asked = Vec::from_iter(lists.iter().map(|it| it.asked()));
    let count = asked.iter().flatten().filter(|it| it.1.is_some()).count();
    (!lists.is_empty()).then(|| format!("opened {count} files of checked folders, {}", sum(&(rest, asked)).to_hex()))
}

pub(super) fn ask(project: Project, folder: &Path, threads: usize) -> Report {
    let folder = folder.to_path_buf();
    report_of(move |stack| run(project, folder, threads, stack))
}

/// Each may name its own of the two folders in an error, since that is a place. All else has to be the same.
pub(super) fn difference(today: &Report, by_bytes: &Report, (folder, second): (&Path, &Path)) -> Option<String> {
    match (&today.0, &by_bytes.0) {
        (Ok(one), Ok(other)) => {
            let Accepted { interface, computed, described } = one;
            let parts = [
                ("interface", *interface == other.interface),
                ("computed bytes", *computed == other.computed),
                ("described definitions", *described == other.described),
            ];
            parts.iter().find(|(_, is_same)| !is_same).map(|(name, _)| format!("it accepts both, with other {name}"))
        }
        (Err(errors), Err(others)) => {
            let count = errors.len().max(others.len());
            let [folder, second] = [folder, second].map(|it| it.display().to_string());
            let is_same = |index: usize| match (errors.get(index), others.get(index)) {
                (Some(error), Some(other)) => error.is_same_in(&folder, other, &second),
                _ => false,
            };
            let index = (0..count).find(|it| !is_same(*it))?;
            Some(format!("it refuses both, the check with {:?} and the bytes with {:?}", errors.get(index), others.get(index)))
        }
        (Ok(_), Err(errors)) => Some(format!("it accepts the check, and refuses the bytes with {:?}", errors.first())),
        (Err(errors), Ok(_)) => Some(format!("it accepts the bytes, and refuses the check with {:?}", errors.first())),
    }
}

/// Copies what both ways came to. Bazel throws away all that a step writes if it fails, but not this.
fn keep(place: &Path, reports: &Option<[Report; 2]>, folders: [&Path; 2]) -> io::Result<()> {
    for (index, way) in ["usual", "by-bytes"].into_iter().enumerate() {
        let to = place.join(way);
        copy_files(&files_below(folders[index])?, folders[index], &to.join("files"))?;
        match reports.as_ref().map(|it| &it[index].0) {
            Some(Ok(Accepted { interface, computed, described })) => {
                std::fs::write(to.join("interface"), interface)?;
                std::fs::write(to.join("computed"), format!("{computed:?}\n"))?;
                std::fs::write(to.join("described"), described.join("\n"))?;
            }
            Some(Err(errors)) => std::fs::write(to.join("errors"), format!("{errors:#?}\n"))?,
            None => {}
        }
    }
    Ok(())
}

fn copy_files(files: &BTreeSet<PathBuf>, from: &Path, to: &Path) -> io::Result<()> {
    std::fs::create_dir_all(to)?;
    files.iter().try_for_each(|place| {
        let copy = to.join(place);
        std::fs::create_dir_all(copy.parent().unwrap_or(to))?;
        std::fs::copy(from.join(place), copy).map(drop)
    })
}

/// A new folder beside this one, with the same files. Whether antt keeps records can hang on what its folder has.
fn copy_of(folder: &Path) -> io::Result<PathBuf> {
    let files = files_below(folder)?;
    let name = folder.file_name().ok_or(io::ErrorKind::InvalidFilename)?.to_string_lossy();
    std::fs::create_dir_all(folder.parent().unwrap_or(folder))?;
    let copy = (0..u32::MAX).find_map(|number| {
        let copy = folder.with_file_name(format!("{name}.by-bytes-{}-{number}", std::process::id()));
        match std::fs::create_dir(&copy) {
            Err(error) if error.kind() == io::ErrorKind::AlreadyExists => None,
            made => Some(made.map(|()| copy)),
        }
    });
    let copy = copy.ok_or(io::ErrorKind::StorageFull)??;
    let is_copied = copy_files(&files, folder, &copy);
    if is_copied.is_err() {
        _ = std::fs::remove_dir_all(&copy);
    }
    is_copied.map(|()| copy)
}

fn took(what: &str, began: Instant) -> String {
    format!("{what}-us {}", began.elapsed().as_micros())
}

type Spent = [u64; 3];

/// For whoever looks for damage in the interfaces, and for all others.
fn spent_on(interfaces: &[Arc<Interface>]) -> [Spent; 2] {
    let all = interfaces.iter().filter_map(|it| Some(it.times()?.so_far()));
    all.fold([[0; 3]; 2], |sum, it| from_fn(|whose| from_fn(|index| sum[whose][index] + it[whose][index])))
}

/// What a way of asking read of the interfaces since `before`.
fn reading(way: &str, interfaces: &[Arc<Interface>], before: [Spent; 2]) -> Option<String> {
    let after = spent_on(interfaces)[1];
    line_on(&format!("{way}-read"), from_fn(|index| after[index] - before[1][index]))
}

fn looking(interfaces: &[Arc<Interface>]) -> Option<String> {
    line_on("looked-at", spent_on(interfaces)[0])
}

fn line_on(what: &str, [bytes, reading, comparing]: Spent) -> Option<String> {
    let [reading, comparing] = [reading, comparing].map(|it| it / 1000);
    (bytes > 0).then(|| format!("{what} {bytes} bytes of interfaces, read in {reading} us, xxh64 in {comparing} us"))
}

/// What the process holds, with its part of the swap, and the most that it has held outside of that. Only Linux says so.
fn held(when: &str) -> Option<String> {
    let status = std::fs::read_to_string("/proc/self/status").ok()?;
    let kb = |name| status.lines().find_map(|it| it.strip_prefix(name))?.trim().strip_suffix(" kB")?.parse::<u64>().ok();
    Some(format!("{when}-kb {} {}", kb("VmRSS:")? + kb("VmSwap:")?, kb("VmHWM:")?))
}

fn cannot<E: Display>(what: &str, folder: &Path) -> impl FnOnce(E) -> String {
    let why = format!("can't {what} {}", folder.display());
    move |error| format!("{why}: {error}")
}

fn no_mark(error: io::Error) -> String {
    format!("can't leave a mark: {error}")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn any_value_turns_it_on_and_only_1_is_the_other_turn() {
        let turns = ["", "0", "1", "2", "10", "yes", "off"].map(|it| turn_in(it.as_ref()));
        let even = Some(Turn::Even);
        assert_eq!(turns, [None, even, Some(Turn::Odd), even, even, even, even]);
    }
}
