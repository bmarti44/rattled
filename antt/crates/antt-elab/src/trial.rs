// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! TRIAL. A check that parks once the library is loaded, and goes on in a fork for each job.

use std::sync::Mutex;
use std::time::Instant;

use crate::plugin::WithPlugins;

/// What a child checks.
pub struct Job {
    pub roots: Vec<String>,
    pub resolver: WithPlugins<'static>,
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

/// What this run doesn't ask, to see what the asking costs: words from a file of the machine that measures. `scan`, `sums`,
/// `lists` and `reads` leave these out for what lies below the cache, and `own=NAME` also for the files in the cache, but for
/// those of the program NAME.
pub fn leaves_out(what: &str) -> bool {
    words().iter().any(|it| it == what)
}

fn words() -> &'static [String] {
    static WORDS: std::sync::OnceLock<Vec<String>> = std::sync::OnceLock::new();
    WORDS.get_or_init(|| {
        let text = std::fs::read_to_string("/tmp/antt-trial/leave-out").unwrap_or_default();
        text.split_whitespace().map(str::to_string).collect()
    })
}

pub(crate) fn trusts(what: &str, module: &str, below: bool) -> bool {
    let own = || words().iter().find_map(|it| it.strip_prefix("own="));
    leaves_out(what)
        && (below || own().is_some_and(|it| !module.contains(it) && !module.starts_with("Program")))
}
