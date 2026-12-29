// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! TRIAL. A check that parks once the library is loaded, and goes on in a fork for each job.

use std::sync::Mutex;
use std::time::Instant;

use crate::plugin::WithPlugins;

/// What a child checks.
pub struct Job {
    pub roots: Vec<String>,
    /// None: the parent's own goes on.
    pub resolver: Option<WithPlugins<'static>>,
}

/// Where the parent stops: with these modules visited, these of them opened, and these items and bodies in. All of it is
/// a hint. What is missing is loaded by the child.
#[derive(Default)]
pub struct Loaded {
    pub modules: Vec<String>,
    pub opened: Vec<String>,
    pub items: Vec<(String, String)>,
    pub bodies: Vec<String>,
}

pub struct Park {
    pub loaded: Loaded,
    /// Returns in a child alone.
    pub next: Box<dyn FnMut() -> Job + Send>,
}

/// Taken by the check that begins next.
pub static PARK: Mutex<Option<Park>> = Mutex::new(None);

/// Whether a check is to say at its end what it has loaded, and what it said.
pub static RECORD: Mutex<(bool, Option<Loaded>)> = Mutex::new((false, None));

/// Whether a step that would hand on an interface answers alone: it writes none, takes the lower steps' as such a step does,
/// and goes by the record of what was judged.
pub static ANSWERS_ALONE: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

pub fn answers_alone() -> bool {
    ANSWERS_ALONE.load(std::sync::atomic::Ordering::Relaxed)
}

/// The numbers of the pieces with one function's definitions, and with the others that reach them.
pub const APART: usize = 1 << 20;

pub fn is_apart(module: &str) -> bool {
    module.contains("1048576") || module.contains("1048577")
}

/// Whether a parent may hold the program's own modules too: those that no such piece is below.
pub static HOLDS_THE_PROGRAM: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
/// Whether one function's proof is all that is asked for.
pub static ONE_ALONE: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

static MARKS: Mutex<Vec<(&'static str, Instant)>> = Mutex::new(Vec::new());

pub fn mark(what: &'static str) {
    MARKS.lock().expect("no panic under it").push((what, Instant::now()));
}

pub fn marks() -> Vec<(&'static str, Instant)> {
    std::mem::take(&mut *MARKS.lock().expect("no panic under it"))
}

/// For this measurement alone: the build whose checked files this one takes as its own, so that a change to the trial
/// doesn't need the library's proof again. The file is on the machine that measures, and nowhere else.
pub(crate) fn stands_in_for() -> Option<String> {
    let build = std::fs::read_to_string("/tmp/antt-trial/build").ok()?;
    Some(build.trim().to_string()).filter(|it| !it.is_empty())
}

/// Whether this process ends when its check has reported, so that nothing needs to be given back.
pub static ENDS_SOON: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

pub fn ends_soon() -> bool {
    ENDS_SOON.load(std::sync::atomic::Ordering::Relaxed)
}

/// Drops it, unless the process is about to end.
#[expect(clippy::mem_forget, reason = "the process ends with it")]
pub fn lets_go<T>(it: T) {
    match ends_soon() {
        true => std::mem::forget(it),
        false => drop(it),
    }
}
