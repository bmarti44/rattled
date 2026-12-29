// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! TRIAL. A process that holds the library and forks for each job, and what a check says for the comparison.
//!
//! It is told what to do by `/tmp/antt-trial/plan`, whose lines have words with tabs between them:
//! - `report NAME`: the check of a crate puts what it found into files that begin with NAME
//! - `record FILE`: and what it loaded into FILE
//! - `park FILE`: loads that, and forks for each `job`
//! - `threads N`: for each child
//! - `memory new`: each child leaves its parent's blocks alone, and takes its own from new pages
//! - `memory forget`: each child ends without tidying up
//! - `job NAME KEEPS FROM TO...`: a child whose authors' files have FROM replaced by TO. KEEPS is `keep` if it is to
//!   find the checked files of the job before it, and else `new`

use std::collections::BTreeMap;
use std::path::Path;
use std::path::PathBuf;
use std::sync::Mutex;
use std::sync::OnceLock;
use std::sync::PoisonError;
use std::time::Duration;
use std::time::Instant;

use antt_elab::artifact::sha256;
use antt_elab::session::Places;
use antt_elab::session::Threads;
use antt_elab::trial::Loaded;
use antt_elab::trial::RECORD;
use antt_elab::trial::mark;
use antt_elab::trial::marks;

use crate::report::Accepted;
use crate::report::Error;

const PLAN: &str = "/tmp/antt-trial/plan";

#[derive(Clone, Default)]
pub(crate) struct Plan {
    report: Option<String>,
    record: Option<String>,
    pub(crate) park: Option<String>,
    threads: usize,
    new_memory: bool,
    forgets: bool,
    /// `answer alone`: no interface is written, and the check goes by the record of what was judged
    pub(crate) answers_alone: bool,
    /// `parts`: the parts of the interface are listed in the report
    pub(crate) lists_parts: bool,
    /// `pieces N`: into how many a large module is divided at the most
    pub(crate) most_pieces: usize,
    /// `apart WORD...`: the definitions whose names have all these words get pieces of their own
    pub(crate) apart: Vec<String>,
    /// `form today`: a private module's pieces are its children, as they were. `form apart`: they are set apart, and whole modules
    /// are imported. Else each item is taken from its piece
    pub(crate) form: String,
    /// `homes FILE`: each item of a private module with its piece
    pub(crate) homes: Option<String>,
    /// `one`: only that function's proof is asked for
    pub(crate) one: bool,
    jobs: Vec<Job>,
}

unsafe extern "C" {
    fn trial_leaves_the_parents_memory_alone();
}

#[derive(Clone)]
pub(crate) struct Job {
    name: String,
    keeps: bool,
    pub(crate) swaps: Vec<(String, String)>,
}

/// The job of this process, if it is a child: when the parent began to fork, and what the memory was then.
static OWN: Mutex<Option<(Job, Instant, Memory)>> = Mutex::new(None);

/// The parts of the interface, for the report.
pub(crate) static PARTS: Mutex<Vec<(String, Vec<u8>)>> = Mutex::new(Vec::new());

/// The threads of a child.
static GROWN: OnceLock<Threads> = OnceLock::new();

#[derive(Clone, Copy, Default)]
struct Memory {
    resident: u64,
    shared: u64,
    private: u64,
}

pub(crate) fn plan() -> Plan {
    let mut plan = Plan { threads: 1, most_pieces: 32, ..Plan::default() };
    for line in std::fs::read_to_string(PLAN).unwrap_or_default().lines() {
        let words = Vec::from_iter(line.split('\t').map(|it| it.replace("\\n", "\n")));
        match (&*words[0], &words[1..]) {
            ("report", [name]) => plan.report = Some(name.clone()),
            ("record", [file]) => plan.record = Some(file.clone()),
            ("park", [file]) => plan.park = Some(file.clone()),
            ("memory", [kind]) => (plan.new_memory, plan.forgets) = (kind == "new", kind == "forget"),
            ("answer", _) => plan.answers_alone = true,
            ("parts", _) => plan.lists_parts = true,
            ("apart", words) => plan.apart = words.to_vec(),
            ("one", _) => plan.one = true,
            ("form", [form]) => plan.form = form.clone(),
            ("homes", [file]) => plan.homes = Some(file.clone()),
            ("pieces", [count]) => plan.most_pieces = count.parse().expect("a number"),
            ("threads", [count]) => plan.threads = count.parse().expect("a number"),
            ("job", [name, keeps, swaps @ ..]) => plan.jobs.push(Job {
                name: name.clone(),
                keeps: keeps == "keep",
                swaps: swaps.chunks_exact(2).map(|it| (it[0].clone(), it[1].clone())).collect(),
            }),
            _ => panic!("the plan has {line}"),
        }
    }
    plan
}

impl Plan {
    pub(crate) fn begins(&self, leaves: &crate::check::Leaves) {
        let is_crates = matches!(leaves, crate::check::Leaves::Interface(_));
        let alone = is_crates && self.answers_alone;
        antt_elab::trial::ANSWERS_ALONE.store(alone, std::sync::atomic::Ordering::Relaxed);
        use antt_elab::trial::{HOLDS_THE_PROGRAM, ONE_ALONE};
        HOLDS_THE_PROGRAM.store(is_crates && !self.apart.is_empty(), std::sync::atomic::Ordering::Relaxed);
        ONE_ALONE.store(is_crates && self.one, std::sync::atomic::Ordering::Relaxed);
        if is_crates && self.record.is_some() {
            lock(&RECORD).0 = true;
        }
    }
}

/// One thread until the fork, so that none has to be ended.
pub(crate) struct Growing(pub(crate) Threads);

impl Growing {
    fn now(&self) -> &Threads {
        GROWN.get().unwrap_or(&self.0)
    }
}

impl Places for Growing {
    fn jobs(&self) -> usize {
        self.now().jobs()
    }
    fn one_is_idle(&self) -> bool {
        self.now().one_is_idle()
    }
    fn one_is_wanted(&self) -> bool {
        self.now().one_is_wanted()
    }
    fn have_room_beside(&self, walks: usize) -> bool {
        self.now().have_room_beside(walks)
    }
    fn room_for(&self, most: usize) -> usize {
        self.now().room_for(most)
    }
    fn lend_to_bodies(&self) -> bool {
        self.now().lend_to_bodies()
    }
    fn have_room_to_fetch(&self) -> bool {
        self.now().have_room_to_fetch()
    }
    fn take(&self) -> Option<usize> {
        self.now().take()
    }
    fn give_back(&self, place: usize) {
        self.now().give_back(place);
    }
}

pub(crate) fn loaded(file: &str) -> Loaded {
    let mut all = Loaded::default();
    for line in std::fs::read_to_string(file).expect("what an earlier check loaded").lines() {
        let mut words = line.splitn(3, '\t').map(String::from);
        let (kind, name) = (words.next().unwrap_or_default(), words.next().unwrap_or_default());
        match &*kind {
            "module" => all.modules.push(name),
            "opened" => all.opened.push(name),
            "item" => all.items.push((name, words.next().unwrap_or_default())),
            _ => all.bodies.push(name),
        }
    }
    all
}

fn write_loaded(file: &str, it: &Loaded) {
    let modules = it.modules.iter().map(|it| format!("module\t{it}\n"));
    let opened = it.opened.iter().map(|it| format!("opened\t{it}\n"));
    let items = it.items.iter().map(|(module, it)| format!("item\t{module}\t{it}\n"));
    let bodies = it.bodies.iter().map(|it| format!("body\t{it}\n"));
    let all = String::from_iter(modules.chain(opened).chain(items).chain(bodies));
    std::fs::write(file, all).expect("a place for what was loaded");
}

/// Runs the plan's jobs, each in a child. Returns in the children alone.
pub(crate) fn serve(plan: &Plan, cache: &Path) -> Job {
    crate::stacks::end_parsers();
    // The scan of the interfaces ends by itself.
    let began = Instant::now();
    while threads() > 3 && began.elapsed() < Duration::from_secs(20) {
        std::thread::sleep(Duration::from_millis(1));
    }
    let held = memory();
    eprintln!(
        "parent: {} threads, {} MiB resident, waited {:.3} s; {}",
        threads(),
        held.resident >> 10,
        began.elapsed().as_secs_f64(),
        said(&marks(), began)
    );
    for job in &plan.jobs {
        if !job.keeps {
            _ = std::fs::remove_dir_all(cache);
            std::fs::create_dir_all(cache).expect("a folder for the job's checked files");
        }
        let began = Instant::now();
        let Some(child) = antt_process_sys::fork() else {
            antt_elab::trial::ENDS_SOON.store(plan.forgets, std::sync::atomic::Ordering::Relaxed);
            if plan.new_memory {
                // SAFETY: this thread is the only one.
                unsafe { trial_leaves_the_parents_memory_alone() };
            }
            mark("forked");
            if plan.threads > 1 {
                _ = GROWN.set(Threads::new(plan.threads, || antt_meter::left(u64::MAX)));
            }
            *lock(&OWN) = Some((job.clone(), began, memory()));
            return job.clone();
        };
        let status = antt_process_sys::wait_for(child);
        eprintln!("job {}: {:.3} s with its end and its report, status {status}", job.name, began.elapsed().as_secs_f64());
    }
    antt_process_sys::exit_now(0)
}

/// Says what the check found. A child ends here.
pub(crate) fn finish(plan: &Plan, result: &Result<Accepted, Vec<Error>>, cache: &Path) {
    mark("the check's result");
    let own = lock(&OWN).take();
    let name = match (&own, &plan.report) {
        (Some((job, ..)), _) => format!("/tmp/antt-trial/{}", job.name),
        (None, Some(name)) => name.clone(),
        (None, None) => return,
    };
    if let Some((job, began, before)) = &own {
        let after = memory();
        let copied = before.shared.saturating_sub(after.shared);
        eprintln!(
            "job {}: {}; {copied} of {} KiB shared pages are its own now, {} KiB private",
            job.name,
            said(&marks(), *began),
            before.shared,
            after.private
        );
    }
    if own.is_none() {
        eprintln!("a check of its own: {}", said(&marks(), Instant::now()));
    }
    if let (Some(file), Some(it)) = (&plan.record, &lock(&RECORD).1) {
        write_loaded(file, it);
    }
    let mut lines = match result {
        Ok(it) => {
            std::fs::write(format!("{name}.interface"), &it.interface).expect("written");
            format!("accepted\ninterface {} {}\n", it.interface.len(), sha256(&it.interface))
        }
        Err(errors) => String::from_iter(errors.iter().map(|it| format!("error {}\n", it.message()))),
    };
    lines.extend(lock(&PARTS).iter().map(|(name, it)| format!("part {name} {} {}\n", it.len(), sha256(it))));
    let mut files = BTreeMap::new();
    list(cache, cache, &mut files);
    lines.extend(files.iter().map(|(path, (size, sum))| format!("file {path} {size} {sum}\n")));
    std::fs::write(format!("{name}.result"), lines).expect("written");
    if own.is_some() {
        antt_process_sys::exit_now(0);
    }
}

fn list(top: &Path, folder: &Path, files: &mut BTreeMap<String, (usize, String)>) {
    for entry in std::fs::read_dir(folder).into_iter().flatten().flatten() {
        let path: PathBuf = entry.path();
        if path.is_dir() {
            list(top, &path, files);
        } else {
            let bytes = std::fs::read(&path).unwrap_or_default();
            let place = path.strip_prefix(top).unwrap_or(&path).display().to_string();
            files.insert(place, (bytes.len(), sha256(&bytes)));
        }
    }
}

fn said(marks: &[(&'static str, Instant)], began: Instant) -> String {
    let since = |it: &Instant| it.saturating_duration_since(began).as_secs_f64();
    let first = marks.first().map(|it| it.1);
    let all = marks.iter().map(|(what, at)| match first.filter(|it| *it < began) {
        Some(first) => format!("{what} at {:.4}", at.duration_since(first).as_secs_f64()),
        None => format!("{what} at {:.4}", since(at)),
    });
    Vec::from_iter(all).join(", ")
}

fn threads() -> usize {
    std::fs::read_dir("/proc/self/task").map_or(0, Iterator::count)
}

/// In KiB.
fn memory() -> Memory {
    let text = std::fs::read_to_string("/proc/self/smaps_rollup").unwrap_or_default();
    let number = |key: &str| -> u64 {
        let line = text.lines().find_map(|it| it.strip_prefix(key)?.strip_prefix(':'));
        line.and_then(|it| it.trim().split(' ').next()?.parse().ok()).unwrap_or(0)
    };
    Memory {
        resident: number("Rss"),
        shared: number("Shared_Dirty"),
        private: number("Private_Dirty"),
    }
}

fn lock<T>(it: &Mutex<T>) -> std::sync::MutexGuard<'_, T> {
    it.lock().unwrap_or_else(PoisonError::into_inner)
}
