// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A process that holds the library gives each step the answer that a fresh check gives.
//!
//! All fresh answers come first, from this process before it holds anything. Then the same checks run as steps, in an order in
//! which each could profit from the one before it, if they weren't apart.
//!
//! A process does that once, so this one starts itself again for each case. All of them share one folder.

use std::path::PathBuf;
use std::process::Command;
use std::sync::Mutex;
use std::sync::OnceLock;
use std::sync::atomic::AtomicBool;
use std::sync::atomic::AtomicUsize;
use std::sync::atomic::Ordering;
use std::time::Duration;

use antt_facade::Files;
use antt_facade::Module;
use antt_facade::Path;
use antt_facade::Project;
use antt_facade::Term;

const LEM: &str = "Prim.Axiom.lem";

/// Whether it was accepted, and the interface with each error in full.
type Answer = (bool, String);

/// One library over the interfaces of others.
#[derive(Clone)]
struct Check {
    what: &'static str,
    below: Vec<&'static [u8]>,
    files: &'static [(&'static str, &'static str)],
    axiom: Option<&'static str>,
    /// The text of a folder's library `Logic`.
    logic: Option<&'static str>,
    /// Whether what is held has to be enough for it.
    is_served: bool,
}

const CASE: &str = "HELD_TEST_CASE";
const FOLDER: &str = "HELD_TEST_FOLDER";

fn in_temp(name: &str) -> PathBuf {
    PathBuf::from(std::env::var_os(FOLDER).unwrap()).join(name)
}

fn as_text(path: PathBuf) -> String {
    path.into_os_string().into_string().unwrap()
}

/// The folder's file has this text already.
fn folder(name: &str, text: &str) -> Project {
    let mut project = Project::default();
    project.add_folder(name, &as_text(in_temp("logic")));
    if is_now(TRANSITIVE) {
        let child = std::fs::read_to_string(in_temp("logic/Child.antt")).unwrap();
        project.hold_folder(name, "Child.antt Lib.antt", format!("{child}\0{text}\0").as_bytes());
    } else {
        project.hold_folder(name, "Lib.antt", format!("{text}\0").as_bytes());
    }
    project
}

fn write_logic(text: &str) {
    std::fs::create_dir_all(in_temp("logic")).unwrap();
    std::fs::write(in_temp("logic/Lib.antt"), text).unwrap();
}

/// Checks the folder into its cache, as the compiler's logic step does.
fn check_folder(text: &str) {
    write_logic(text);
    if is_now(TRANSITIVE) {
        std::fs::write(in_temp("logic/Child.antt"), CHILD).unwrap();
    }
    let name = if is_now(PARTIAL) { "Other" } else { "Logic" };
    let mut project = folder(name, text);
    project.check_whole(name);
    let report = antt_facade::check(project, &as_text(in_temp("checked")), 2);
    assert!(report.is_accepted(), "{:?}", report.error(0));
    if is_now(TRANSITIVE) {
        // The import has a new text but the same meaning. The module above can still have its old file.
        std::fs::write(in_temp("logic/Child.antt"), format!("-- a new line\n{CHILD}")).unwrap();
    }
}

/// What a check has from below.
fn library(check: &Check) -> Project {
    let mut project = check.logic.map(|text| folder("Logic", text)).unwrap_or_default();
    if check.logic.is_some() && !is_now(UNPREPARED) {
        project.add_cache(&as_text(in_temp("checked")));
    }
    check.below.iter().for_each(|it| project.add_interface(it));
    project
}

fn path(name: &str) -> Path {
    let mut path = Path::default();
    name.split('.').for_each(|part| path.push(part));
    path
}

const IN_LAYERS: &str = "a failed export in layers";

/// Large enough to be checked in layers. Finding both errors calls for another check of the whole module.
fn broken(name: &str) -> Module {
    let mut module = Module::default();
    for index in 0..600u32 {
        let (value, ty) = (format!("value{index}-it"), format!("type{index}-it"));
        let wrong = matches!(index, 3 | 50);
        let (library, item) = if wrong { ("Below", "Two") } else { ("Prim.Native.Nat", "ℕ") };
        module.define(&value, Term::global(path(name), &ty), Term::Number(index.into()), false, index);
        module.define(&ty, Term::Universe(0), Term::global(path(library), item), wrong, index);
    }
    module
}

fn report(name: &str, check: &Check, mut project: Project, cache: PathBuf) -> antt_facade::Report {
    if check.what == IN_LAYERS {
        project.add_module(&path(name), broken(name));
    } else {
        let mut files = Files::default();
        for (location, (file, text)) in check.files.iter().enumerate() {
            files.add(file, text, location as u32);
        }
        project.add_files(&path(name), files);
    }
    project.export(&path(name));
    check.axiom.iter().for_each(|it| project.accept_axiom(it));

    antt_facade::check(project, &as_text(cache), 2)
}

fn answer(check: &Check, project: Project, cache: PathBuf) -> Answer {
    let report = report("Own", check, project, cache);
    if report.is_accepted() {
        return (true, format!("{:?}", report.interface()));
    }
    let errors = (0..report.error_count()).map(|it| format!("{:?}", report.error(it)));
    (false, Vec::from_iter(errors).join("\n"))
}

fn below(name: &str, limit: usize) -> &'static [u8] {
    let text = format!(
        "from Prim.Native.Nat use ℕ, ◌≤◌\npub limit : ℕ\nlimit = {limit}\npub law : limit ≤ {limit}\nunfolding limit\nlaw = omega\n\
         pub data Two : Type 0 where\n  left : Two\n  right : Two\n"
    );
    let files = vec![("Lib.antt", &*text.leak())].leak();
    let check = Check { what: "below", below: Vec::new(), files, axiom: None, logic: None, is_served: false };
    let report = report(name, &check, Project::default(), in_temp(&format!("{name}-{limit}")));
    assert!(report.is_accepted());
    report.interface().to_vec().leak()
}

const PLAIN: &str = "from Below use limit, law
from Prim.Native.Nat use ◌≤◌
pub mine : limit ≤ 2
mine = law
";
const EDITED: &str = "from Below use limit, law
from Prim.Native.Nat use ◌≤◌
pub mine : limit ≤ 2
mine = let it : limit ≤ 2 = law in it
";
const FAILS: &str = "from Below use limit, law
from Prim.Native.Nat use ◌≤◌
pub mine : limit ≤ 1
mine = law
";
const MORE: &str = "from Below use limit, law
from Prim.Native.Nat use ◌≤◌
pub mine : limit ≤ 2
mine = law
pub wrong : 1 ≤ 2
wrong = omega
";
const STATES: &str = "from Prim.Native.Nat use ◌≤◌
axiom pub wrong : 2 ≤ 1
";
const USES: &str = "from Prim.Native.Nat use ◌≤◌
pub relies : 2 ≤ 1
relies = wrong
";
const BY_LEM: &str = "pub from Prim.Axiom use Lem
from Prim.Axiom use lem
pub it : Lem {0}
it = lem
";
const OTHER: &str = "from Prim.Native.Nat use ◌≤◌
pub small : 1 ≤ 2
small = omega
";
const USES_OTHER: &str = "from Own.Other use small
from Prim.Native.Nat use ◌≤◌
pub mine : 1 ≤ 2
mine = small
";

const UNPREPARED: &str = "a folder without a cache";
const PARTIAL: &str = "a cache that lacks the imported folder";
const TRANSITIVE: &str = "a checked module over a changed import";
const CHILD: &str = "from Prim.Native.Nat use ℕ\nabbrev pub number : ℕ\nnumber = 1\n";
const PARENT: &str = "pub mod Child\nfrom Logic.Child use number\nfrom Prim.Native.Nat use ℕ\nabbrev pub limit : ℕ\nlimit = number\n";
const CASES: [&str; 26] = [
    "the first alone",
    IN_LAYERS,
    "a second",
    "a third",
    "a first that moves",
    "a folder",
    UNPREPARED,
    PARTIAL,
    TRANSITIVE,
    "an axiom below",
    "many",
    "the library changes between two steps",
    "the library changes during a step",
    "another library below",
    "one more library below",
    "a step that breaks off",
    "an old result in the way",
    "an input in place of the result",
    "a step in another folder",
    "a different output",
    "a different working directory",
    "a working directory outside UTF-8",
    "no room at the start",
    "cancelled before the first step",
    "no longer writing the output",
    "the process is killed",
];

/// The one that runs in this process.
static NOW: OnceLock<String> = OnceLock::new();

fn is_now(case: &str) -> bool {
    NOW.get().is_some_and(|it| it == case)
}

fn start(case: &str) -> Command {
    let mut it = Command::new(std::env::current_exe().unwrap());
    it.env(CASE, case);
    it
}

fn main() {
    let selected = std::env::var(CASE).ok();
    // The guard tests can ask for a single case from outside. Give that case a folder too.
    if selected.is_none() || std::env::var_os(FOLDER).is_none() {
        let folder = std::env::temp_dir().join(format!("antt-held-{}", std::process::id()));
        if let Some(name) = &selected {
            assert!(CASES.contains(&name.as_str()), "unknown case: {name}");
        }
        for case in CASES {
            if selected.as_deref().is_some_and(|it| it != case) {
                continue;
            }
            println!("== {case}");
            std::fs::create_dir_all(&folder).unwrap();
            let status = start(case).env(FOLDER, &folder).status().unwrap();
            std::fs::remove_dir_all(&folder).unwrap();
            assert!(status.success(), "{case}");
        }
        return;
    }
    let case = selected.unwrap();
    NOW.set(case.clone()).unwrap();
    let plain = || checks()[2].clone();
    match case.as_str() {
        // What the host accepts for itself is no step's.
        "an axiom below" => compare(checks(), 1),
        "the first alone" => {
            compare(checks(), 2);
            antt_facade::watch(&as_text(in_temp("logic")));
            antt_facade::before_serving(&mut Project::default());
            let end = serve(compares);
            assert!(!end.has_run() && end.said().contains("only once"), "{}", end.said());
        }
        IN_LAYERS => {
            let broken = Check { what: IN_LAYERS, files: &[], ..plain() };
            compare(vec![plain(), broken, plain()], 2);
        }
        "a folder" | PARTIAL => compare(checks_of_a_folder(), 2),
        TRANSITIVE => {
            let mut checks = checks_of_a_folder();
            for check in &mut checks {
                check.logic = Some(PARENT);
            }
            compare(checks, 2);
        }
        UNPREPARED => {
            let mut checks = checks_of_a_folder();
            for check in &mut checks {
                check.is_served = false;
            }
            compare(checks, 2);
        }
        // As in the compiler.
        "a second" => std::thread::spawn(|| compare(checks(), 1)).join().unwrap(),
        "many" => {
            let [_, _, plain, edited, fails, ..] = &checks()[..] else { panic!() };
            compare([plain, edited, fails, edited].map(Check::clone).to_vec(), MANY / 4);
        }
        "a third" => {
            begin(checks(), 1);
            std::thread::spawn(|| {
                loop {
                    std::thread::park();
                }
            });
            refused("the process has 3 threads, and not the 2 that belong here", 0);
        }
        "a first that moves" => {
            *MOVES.lock().unwrap() = Some(std::thread::current());
            let second = std::thread::spawn(|| {
                let _wake = Wake;
                // The caller that waits for the host has to name both sleeping threads.
                begin(checks(), 1);
                refused("isn't asleep where it was", 1);
            });
            // Where copies are unavailable the worker refuses before a call to compares.
            while cfg!(target_os = "linux") && MOVES.lock().unwrap().is_some() {
                std::thread::park();
            }
            second.join().unwrap();
        }
        "the library changes between two steps" | "the library changes during a step" => {
            begin(checks_of_a_folder(), 1);
            refused("logic/Lib.antt has changed since this process read the library", CHANGES_AFTER);
        }
        "another library below" => {
            // It passes over this one, and not over the first.
            let files = &[("Lib.antt", FAILS)];
            let other = Check { what: "over another library", below: vec![below("Below", 1)], files, ..plain() };
            begin(vec![plain(), other], 1);
            refused("another lower steps", 1);
        }
        "one more library below" => {
            let two = vec![below("Below", 2), below("Beside", 2)];
            begin(vec![plain(), Check { below: two, ..plain() }], 1);
            refused("another number of lower steps", 1);
        }
        "a step that breaks off" => {
            begin(checks(), 1);
            refused("broke off", CHANGES_AFTER);
        }
        "an old result in the way" => {
            begin(checks(), 1);
            refused("an old result is in the way", CHANGES_AFTER);
        }
        "an input in place of the result" => {
            begin(checks(), 1);
            let end = serve(compares);
            assert!(!end.has_run());
            if cfg!(target_os = "linux") {
                assert!(end.said().contains("an old result is in the way"), "{}", end.said());
                assert_eq!(DONE.load(Ordering::Relaxed), CHANGES_AFTER);
                assert_eq!(std::fs::read_to_string(in_temp("made")).unwrap(), "input");
                assert!(in_temp("made.cache").is_dir());
            } else {
                assert!(end.said().contains("only on Linux"), "{}", end.said());
            }
            assert!(left_beside().is_empty());
        }
        "a step in another folder" => {
            begin(checks(), 1);
            let end = serve(compares_none);
            let why = if cfg!(target_os = "linux") {
                "a folder that isn't its own"
            } else {
                "only on Linux can a process that holds a library copy itself"
            };
            assert!(!end.has_run());
            assert!(end.said().contains(why), "{}", end.said());
        }
        "cancelled before the first step" => {
            begin(checks(), 1);
            antt_facade::stop_serving();
            let end = serve(compares);
            assert!(!end.has_run());
            assert_eq!(end.said(), "a process can serve steps only once");
            assert_eq!(DONE.load(Ordering::Relaxed), 0);
            assert!(left_beside().is_empty());
        }
        "no room at the start" => {
            begin(checks(), 1);
            let end = serve(compares);
            assert!(!end.has_run());
            assert_eq!(end.said(), "an old result is in the way");
            assert_eq!(DONE.load(Ordering::Relaxed), 0);
            assert!(left_beside().is_empty());
        }
        "a different output" | "no longer writing the output" | "a different working directory" => {
            begin(checks(), 1);
            refused("the output name, working directory or whether to write it changed", 1);
            assert!(!in_temp("elsewhere").exists());
        }
        "a working directory outside UTF-8" => {
            #[cfg(target_os = "linux")]
            {
                use std::os::unix::ffi::OsStrExt;
                begin(checks(), 1);
                let dir = in_temp("").join(std::ffi::OsStr::from_bytes(b"bad-\xff"));
                std::fs::create_dir(&dir).unwrap();
                std::env::set_current_dir(&dir).unwrap();
                let problem = antt_facade::output_problem("result");
                assert_eq!(problem.count(), 1);
                assert!(problem.get(0).contains("the working directory is not UTF-8"));
                assert_eq!(antt_facade::output_problem(&as_text(in_temp("result"))).count(), 0);
                refused("the working directory is not UTF-8", 0);
                assert_eq!(std::fs::read_dir(dir).unwrap().count(), 0);
            }
        }
        "is killed" => {
            begin(checks(), 1);
            serve(compares);
        }
        "the process is killed" => is_killed(),
        _ => panic!("no such case"),
    }
}

/// Its copy ends too, and the next process removes what it left.
fn is_killed() {
    if cfg!(not(target_os = "linux")) {
        return;
    }
    let mut killed = start("is killed").spawn().unwrap();
    while !in_temp("sleeps").exists() {
        assert!(killed.try_wait().unwrap().is_none());
        std::thread::sleep(Duration::from_millis(5));
    }
    killed.kill().unwrap();
    killed.wait().unwrap();
    assert_eq!(left_beside().len(), 1);
    std::thread::sleep(2 * A_WHILE);
    assert!(!in_temp("wakes").exists(), "the copy goes on after its process was killed");
    compare(vec![checks()[2].clone()], 2);
}

/// The folders of sessions.
fn left_beside() -> Vec<std::ffi::OsString> {
    let names = in_temp("").read_dir().unwrap().map(|it| it.unwrap().file_name());
    names.filter(|it| it.to_string_lossy().contains(".session-")).collect()
}

const A_WHILE: Duration = Duration::from_secs(1);
const CHANGES_AFTER: usize = 3;
const STACK: usize = 4 << 20;

fn checks() -> Vec<Check> {
    let two = below("Below", 2);
    let check = |what, files, is_served| Check { what, below: vec![two], files, axiom: None, logic: None, is_served };
    vec![
        // Its axiom mustn't be left to those after it.
        Check { axiom: Some(LEM), ..check("accepts an axiom first", &[("Lib.antt", BY_LEM)], false) },
        check("uses the axiom next", &[("Lib.antt", BY_LEM)], true),
        check("plain", &[("Lib.antt", PLAIN)], true),
        check("an edited proof", &[("Lib.antt", EDITED)], true),
        check("a proof that fails", &[("Lib.antt", FAILS)], true),
        check("states an axiom", &[("Lib.antt", STATES)], true),
        check("uses its name", &[("Lib.antt", USES)], true),
        check("one more item", &[("Lib.antt", MORE)], true),
        check("uses its name again", &[("Lib.antt", USES)], true),
        check("one more module", &[("Lib.antt", "pub mod Other\npub mod Uses\n"), ("Other.antt", OTHER), ("Uses.antt", USES_OTHER)], true),
        check("without the module", &[("Lib.antt", "pub mod Uses\n"), ("Uses.antt", USES_OTHER)], true),
        Check { axiom: Some(LEM), ..check("accepts an axiom", &[("Lib.antt", BY_LEM)], false) },
        check("uses the axiom", &[("Lib.antt", BY_LEM)], true),
        check("plain again", &[("Lib.antt", PLAIN)], true),
    ]
}

const ACCEPTED: [&str; 11] = [
    "accepts an axiom first",
    "plain",
    "an edited proof",
    "one more item",
    "one more module",
    "accepts an axiom",
    "plain again",
    "over a folder",
    "over it again",
    "over it at last",
    "over another library",
];

const ONE: &str = "from Prim.Native.Nat use ℕ\nabbrev pub limit : ℕ\nlimit = 1\n";
const TWO: &str = "from Prim.Native.Nat use ℕ\nabbrev pub limit : ℕ\nlimit = 2\n";

fn checks_of_a_folder() -> Vec<Check> {
    const OWN: &[(&str, &str)] = &[(
        "Lib.antt",
        "from Logic use limit\nfrom Prim.Native.Nat use ◌≤◌\npub is_small : limit ≤ 1\nis_small = omega\n",
    )];
    const BY_MORE: &[(&str, &str)] =
        &[("Lib.antt", "from Logic use more\nfrom Prim.Native.Nat use ℕ\npub same : ℕ\nsame = more\n")];
    let check =
        |what, files| Check { what, below: Vec::new(), files, axiom: None, logic: Some(ONE), is_served: true };
    vec![
        check("over a folder", OWN),
        check("over it again", OWN),
        check("uses what the folder lacks", BY_MORE),
        check("over it at last", OWN),
    ]
}

/// The checks, the fresh answers, and how often all of them run.
static ALL: OnceLock<(Vec<Check>, Vec<Answer>, usize)> = OnceLock::new();
/// How many steps were answered.
static DONE: AtomicUsize = AtomicUsize::new(0);
static LEFT_BEHIND: AtomicBool = AtomicBool::new(false);
static LIBRARY: Mutex<Option<Project>> = Mutex::new(None);
/// Who has to go on once the first step was answered.
static MOVES: Mutex<Option<std::thread::Thread>> = Mutex::new(None);

/// Also wake the first thread if the second ends before the first answer.
struct Wake;

impl Drop for Wake {
    fn drop(&mut self) {
        if let Some(it) = MOVES.lock().unwrap().take() {
            it.unpark();
        }
    }
}

fn begin(checks: Vec<Check>, rounds: usize) {
    write_logic(ONE);
    if !is_now(UNPREPARED) {
        checks[0].logic.iter().for_each(|it| check_folder(it));
    }
    std::fs::write(in_temp("job"), "0").unwrap();
    let fresh = |(nth, it)| {
        let cache = in_temp(&format!("fresh-{nth}"));
        // (a process that was killed may have left one)
        _ = std::fs::remove_dir_all(&cache);
        answer(it, library(it), cache)
    };
    let fresh = Vec::from_iter(checks.iter().enumerate().map(fresh));
    for (check, (is_accepted, said)) in checks.iter().zip(&fresh) {
        assert_eq!(*is_accepted, ACCEPTED.contains(&check.what), "{}: {said}", check.what);
        if check.what == IN_LAYERS {
            assert_eq!(said.lines().count(), 2, "{said}");
        }
    }

    let compiler = std::env::current_exe().unwrap();
    let same = antt_facade::output_problem(&as_text(compiler.clone()));
    assert_eq!(same.count(), 1);
    assert!(same.get(0).contains("would overwrite an input"));
    antt_facade::watch(&as_text(in_temp("logic")));
    let alias = in_temp("result.left_out");
    std::os::unix::fs::symlink(compiler, &alias).unwrap();
    let beside = antt_facade::output_problem(&as_text(in_temp("result")));
    assert_eq!(beside.count(), 1);
    assert!(beside.get(0).contains("would overwrite an input"));
    std::fs::remove_file(alias).unwrap();
    let inside = antt_facade::output_problem(&as_text(in_temp("logic/result")));
    assert_eq!(inside.count(), 1);
    assert!(inside.get(0).contains("outside the library folders"));
    assert_eq!(antt_facade::output_problem(&as_text(in_temp("result"))).count(), 0);
    let mut held = library(&Check { files: &[], ..checks[0].clone() });
    if is_now("an axiom below") {
        held.accept_axiom(LEM);
    }
    antt_facade::before_serving(&mut held);
    *LIBRARY.lock().unwrap() = Some(held);
    assert!(ALL.set((checks, fresh, rounds)).is_ok());
}

/// The answer, and what it should be.
fn at(step: usize) -> (&'static Check, &'static Answer, usize, usize) {
    let (checks, fresh, rounds) = ALL.get().unwrap();
    let nth = step % checks.len();
    (&checks[nth], &fresh[nth], step / checks.len(), rounds * checks.len())
}

fn step() {
    if LEFT_BEHIND.swap(true, Ordering::Relaxed) {
        return antt_facade::tell(false, "an earlier step left something behind");
    }
    let step = DONE.load(Ordering::Relaxed);
    if std::fs::read_to_string(in_temp("job")).unwrap() != step.to_string() {
        return antt_facade::tell(false, "an old job");
    }
    if step == CHANGES_AFTER {
        misbehaves();
    }

    let (check, _, round, _) = at(step);
    let own = PathBuf::from(antt_facade::step_folder().get(0));
    let held = LIBRARY.lock().unwrap().take();
    // In every other round a step takes over the project that the process began.
    let project = held.filter(|_| check.is_served && round % 2 == 1).unwrap_or_else(|| library(check));
    let cache = if is_now("a step in another folder") { in_temp("elsewhere") } else { own.join("output.cache") };
    let (is_accepted, said) = answer(check, project, cache);
    // (a step that fails may have written something too)
    std::fs::write(own.join("output"), step.to_string()).unwrap();
    antt_facade::tell(is_accepted, &said);
}

fn misbehaves() {
    if is_now("a step that breaks off") {
        std::process::exit(0);
    }
    if is_now("the library changes during a step") {
        // By now the other process has looked for the first time.
        std::thread::sleep(A_WHILE);
        write_logic(TWO);
    }
    if is_now("is killed") {
        std::fs::write(in_temp("sleeps"), "").unwrap();
        std::thread::sleep(A_WHILE);
        std::fs::write(in_temp("wakes"), "").unwrap();
    }
}

fn compares() -> bool {
    static FROM_HELD: AtomicUsize = AtomicUsize::new(0);
    let done = DONE.fetch_add(1, Ordering::Relaxed);
    let (check, fresh, round, _) = at(done);
    let (last, from_held) = (antt_facade::last(), antt_facade::from_held());
    println!("round {round}: {}: accepted: {}, from what is held: {from_held}", check.what, last.is_ok());
    assert_eq!((last.is_ok(), last.said()), (fresh.0, &*fresh.1), "{}", check.what);
    // The first one of all finds nothing loaded.
    let is_served = check.is_served && done > 0;
    assert_eq!(from_held - FROM_HELD.swap(from_held, Ordering::Relaxed), usize::from(is_served), "{}", check.what);

    // The result is in its place if the step has passed, and nothing is there if it hasn't.
    let made = std::fs::read_to_string(in_temp("made")).ok();
    assert_eq!(made, last.is_ok().then(|| done.to_string()), "{}", check.what);
    assert_eq!(in_temp("made.cache").exists(), last.is_ok(), "{}", check.what);
    remembers_its_size(done + 1);
    drop(Wake);
    true
}

fn compares_none() -> bool {
    false
}

fn has_room() -> bool {
    if DONE.load(Ordering::Relaxed) == CHANGES_AFTER {
        if is_now("an old result in the way") {
            // The host removed the theorem but couldn't remove a list beside it.
            std::fs::remove_file(in_temp("made")).unwrap();
            return false;
        }
        if is_now("an input in place of the result") {
            // The host refuses before removing anything. The session may not remove the input for it.
            return false;
        }
    }
    // Like the command, the host removes its last result once it has checked the output name.
    match std::fs::remove_file(in_temp("made")) {
        Ok(()) => true,
        Err(why) => why.kind() == std::io::ErrorKind::NotFound,
    }
}

fn has_more() -> bool {
    let done = DONE.load(Ordering::Relaxed);
    // A copy that is there already mustn't have looked for it.
    std::fs::write(in_temp("job"), done.to_string()).unwrap();
    if done == CHANGES_AFTER && is_now("an input in place of the result") {
        std::fs::write(in_temp("input"), "input").unwrap();
        std::fs::remove_file(in_temp("made")).unwrap();
        std::fs::hard_link(in_temp("input"), in_temp("made")).unwrap();
    }
    if done == CHANGES_AFTER && is_now("the library changes between two steps") {
        write_logic(TWO);
    }
    done < at(done).3
}

const MANY: usize = 200;

/// It mustn't grow with each step.
fn remembers_its_size(done: usize) {
    static AFTER_TEN: AtomicUsize = AtomicUsize::new(0);
    if done != 10 && done != MANY {
        return;
    }
    let status = std::fs::read_to_string("/proc/self/status").unwrap();
    let resident = status.lines().find_map(|it| it.strip_prefix("VmRSS:")).unwrap();
    let size = resident.trim().trim_end_matches(" kB").parse::<usize>().unwrap();
    println!("after {done} steps it holds {size} kB");
    match done {
        10 => AFTER_TEN.store(size, Ordering::Relaxed),
        _ => assert!(size * 10 <= AFTER_TEN.load(Ordering::Relaxed) * 11, "it grows"),
    }
}

/// The same calls as the compiler, in particular on the same threads.
fn serve(answer: fn() -> bool) -> antt_facade::Stepped {
    let run = move || {
        let output = if is_now("a working directory outside UTF-8") {
            String::from("made")
        } else if is_now("a different working directory") {
            std::env::set_current_dir(in_temp("")).unwrap();
            String::from("made")
        } else {
            as_text(in_temp("made"))
        };
        let mut room = !is_now("no room at the start");
        loop {
            let again = DONE.load(Ordering::Relaxed) != 0;
            let name = if again && is_now("a different output") { as_text(in_temp("elsewhere")) } else { output.clone() };
            let write = !(again && is_now("no longer writing the output"));
            if antt_facade::serve(&name, write, room) {
                let thread = std::thread::Builder::new().stack_size(STACK).spawn(|| {
                    step();
                    antt_facade::end_step();
                });
                antt_facade::serve_copy(thread.is_ok());
                panic!("a copy returned");
            }
            if !antt_facade::last().has_run() || !answer() || !has_more() {
                break;
            }
            room = has_room();
            if is_now("a different working directory") {
                std::fs::create_dir(in_temp("new")).unwrap();
                std::env::set_current_dir(in_temp("new")).unwrap();
            }
        }
        let last = antt_facade::last();
        if !last.has_run() {
            // Even a host that tries again before stopping can get no further step.
            assert!(!antt_facade::serve(&output, true, true));
            assert_eq!(antt_facade::last().said(), "a process can serve steps only once");
        }
        antt_facade::stop_serving();
        last
    };
    std::thread::Builder::new().stack_size((1 << 30) + STACK).spawn(run).unwrap().join().unwrap()
}

fn compare(checks: Vec<Check>, rounds: usize) {
    let all = checks.len() * rounds;
    begin(checks, rounds);
    let end = serve(compares);
    if cfg!(not(target_os = "linux")) {
        assert!(!end.has_run());
        println!("no session here: {}", end.said());
        return;
    }
    assert!(end.has_run(), "{}", end.said());
    assert_eq!(DONE.load(Ordering::Relaxed), all);
    assert!(left_beside().is_empty());
}

/// The steps end after so many, for this reason.
fn refused(why: &str, after: usize) {
    let end = serve(compares);
    println!("no answer: {}", end.said());
    assert!(!end.has_run());
    if cfg!(target_os = "linux") {
        assert!(end.said().contains(why), "expected {why:?} in {:?}", end.said());
        assert_eq!(DONE.load(Ordering::Relaxed), after);
        assert!(!in_temp("made").exists() || after == 0 || why.contains("asleep"));
    } else {
        assert!(end.said().contains("only on Linux"), "{}", end.said());
    }
    assert!(left_beside().is_empty());
}
