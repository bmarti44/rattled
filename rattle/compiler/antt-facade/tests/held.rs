// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A process that holds the library gives each step the answer that a fresh check gives.
//!
//! All fresh answers come first, from this process before it holds anything. Then the same checks run as steps, in an order in
//! which each could profit from the one before it, if they weren't apart.
//!
//! A process does that once, so this one starts itself again for each case.

use std::process::Command;
use std::sync::Mutex;
use std::sync::OnceLock;
use std::sync::atomic::AtomicBool;
use std::sync::atomic::AtomicUsize;
use std::sync::atomic::Ordering;

use antt_facade::Files;
use antt_facade::Path;
use antt_facade::Project;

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
    /// The text of a folder's library `Logic`, which is written there first.
    logic: Option<&'static str>,
    /// Whether what is held has to be enough for it.
    is_served: bool,
}

/// A copy of the process finds what the others left, as an edit does.
fn in_temp(name: &str) -> std::path::PathBuf {
    static PROCESS: OnceLock<u32> = OnceLock::new();
    let process = PROCESS.get_or_init(std::process::id);
    std::env::temp_dir().join(format!("antt-held-{process}-{name}"))
}

fn folder(text: &str) -> Project {
    let mut project = Project::default();
    std::fs::create_dir_all(in_temp("logic")).unwrap();
    std::fs::write(in_temp("logic").join("Lib.antt"), text).unwrap();
    project.add_folder("Logic", in_temp("logic").to_str().unwrap());
    project.hold_folder("Logic", "Lib.antt", format!("{text}\0").as_bytes());
    project
}

/// Checks a folder into its cache, as the compiler's logic step does.
fn check_folder(text: &str) {
    let mut project = folder(text);
    project.check_whole("Logic");
    let report = antt_facade::check(project, in_temp("checked").to_str().unwrap(), 2);
    assert!(report.is_accepted(), "{:?}", report.error(0));
}

/// What a check has from below.
fn library(check: &Check) -> Project {
    let mut project = check.logic.map(folder).unwrap_or_default();
    if check.logic.is_some() {
        // It was made from the first text, whatever the text is now.
        project.add_cache(in_temp("checked").to_str().unwrap());
    }
    check.below.iter().for_each(|it| project.add_interface(it));
    project
}

fn report(name: &str, check: &Check, mut project: Project, cache: &str) -> antt_facade::Report {
    let mut path = Path::default();
    path.push(name);
    let mut files = Files::default();
    for (location, (file, text)) in check.files.iter().enumerate() {
        files.add(file, text, location as u32);
    }
    project.add_files(&path, files);
    project.export(&path);
    check.axiom.iter().for_each(|it| project.accept_axiom(it));

    antt_facade::check(project, in_temp(cache).to_str().unwrap(), 2)
}

fn answer(check: &Check, project: Project, cache: &str) -> Answer {
    let report = report("Own", check, project, cache);
    if report.is_accepted() {
        return (true, format!("{:?}", report.interface()));
    }
    let errors = (0..report.error_count()).map(|it| format!("{:?}", report.error(it)));
    (false, Vec::from_iter(errors).join("\n"))
}

fn below(name: &str, limit: usize) -> &'static [u8] {
    let text = format!(
        "from Prim.Native.Nat use ℕ, ◌≤◌\npub limit : ℕ\nlimit = {limit}\npub law : limit ≤ {limit}\nunfolding limit\nlaw = omega\n"
    );
    let files = vec![("Lib.antt", &*text.leak())].leak();
    let check = Check { what: "below", below: Vec::new(), files, axiom: None, logic: None, is_served: false };
    let report = report(name, &check, Project::default(), &format!("{name}-{limit}"));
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

const CASE: &str = "HELD_TEST_CASE";

fn main() {
    let Ok(case) = std::env::var(CASE) else {
        for case in ["the first alone", "a second", "a third", "a first that moves", "a folder", "an axiom below", "many"] {
            println!("== {case}");
            let own = std::env::current_exe().unwrap();
            assert!(Command::new(own).env(CASE, case).status().unwrap().success(), "{case}");
        }
        return;
    };
    match case.as_str() {
        "the first alone" => compare(checks(), 2),
        "a folder" => compare(checks_of_a_folder(), 2),
        // What the host accepts for itself is no step's.
        "an axiom below" => {
            ACCEPTS_FOR_ITSELF.store(true, Ordering::Relaxed);
            compare(checks(), 1);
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
        _ => {
            begin(checks(), 1);
            *MOVES.lock().unwrap() = Some(std::thread::current());
            let second = std::thread::spawn(|| refused("isn't asleep where it was", 1));
            while MOVES.lock().unwrap().is_some() {
                std::thread::park();
            }
            second.join().unwrap();
        }
    }
}

fn checks() -> Vec<Check> {
    let (two, one, beside) = (below("Below", 2), below("Below", 1), below("Beside", 2));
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
        // The proof above passes over the one library, and not over the other.
        Check { below: vec![one], ..check("a lower library that says less", &[("Lib.antt", FAILS)], false) },
        check("the first lower library again", &[("Lib.antt", FAILS)], true),
        Check { below: vec![two, beside], ..check("one more lower library", &[("Lib.antt", PLAIN)], false) },
        Check { below: Vec::new(), ..check("no lower library", &[("Lib.antt", PLAIN)], false) },
        check("plain again", &[("Lib.antt", PLAIN)], true),
    ]
}

const ACCEPTED: [&str; 10] = [
    "accepts an axiom first",
    "plain",
    "an edited proof",
    "one more item",
    "one more module",
    "accepts an axiom",
    "a lower library that says less",
    "one more lower library",
    "plain again",
    "uses what the folder has now",
];

/// A folder's library changes between two checks, and back.
fn checks_of_a_folder() -> Vec<Check> {
    const ONE: &str = "from Prim.Native.Nat use ℕ\nabbrev pub limit : ℕ\nlimit = 1\n";
    const TWO: &str = "from Prim.Native.Nat use ℕ\nabbrev pub limit : ℕ\nlimit = 2\n";
    const MORE: &str = "from Prim.Native.Nat use ℕ\nabbrev pub limit : ℕ\nlimit = 1\npub more : ℕ\nmore = 3\n";
    const OWN: &[(&str, &str)] = &[(
        "Lib.antt",
        "from Logic use limit\nfrom Prim.Native.Nat use ◌≤◌\npub is_small : limit ≤ 1\nis_small = omega\n",
    )];
    const BY_MORE: &[(&str, &str)] =
        &[("Lib.antt", "from Logic use more\nfrom Prim.Native.Nat use ℕ\npub same : ℕ\nsame = more\n")];
    let check = |what, files, logic, is_served| Check {
        what,
        below: Vec::new(),
        files,
        axiom: None,
        logic: Some(logic),
        is_served,
    };
    vec![
        check("over a folder", OWN, ONE, true),
        check("over it again", OWN, ONE, true),
        check("over a folder where that is false", OWN, TWO, false),
        check("uses what the folder lacks", BY_MORE, ONE, true),
        check("uses what the folder has now", BY_MORE, MORE, false),
        check("over the first folder", OWN, ONE, true),
    ]
}

/// The checks, the fresh answers, and how often all of them run.
static ALL: OnceLock<(Vec<Check>, Vec<Answer>, usize)> = OnceLock::new();
/// How many steps were answered.
static DONE: AtomicUsize = AtomicUsize::new(0);
static LEFT_BEHIND: AtomicBool = AtomicBool::new(false);
static ACCEPTS_FOR_ITSELF: AtomicBool = AtomicBool::new(false);
static LIBRARY: Mutex<Option<Project>> = Mutex::new(None);
/// Who has to go on once the first step was answered.
static MOVES: Mutex<Option<std::thread::Thread>> = Mutex::new(None);

fn begin(checks: Vec<Check>, rounds: usize) {
    checks[0].logic.iter().for_each(|it| check_folder(it));
    std::fs::write(in_temp("job"), "0").unwrap();
    let fresh = checks.iter().enumerate().map(|(nth, it)| answer(it, library(it), &format!("fresh-{nth}")));
    let fresh = Vec::from_iter(fresh);
    for (check, (is_accepted, said)) in checks.iter().zip(&fresh) {
        let is_expected = ACCEPTED.contains(&check.what) || check.what.starts_with("over") && check.is_served;
        assert_eq!(*is_accepted, is_expected, "{}: {said}", check.what);
    }
    let mut held = library(&Check { files: &[], ..checks[0].clone() });
    if ACCEPTS_FOR_ITSELF.load(Ordering::Relaxed) {
        held.accept_axiom(LEM);
    }
    antt_facade::hold(&mut held);
    *LIBRARY.lock().unwrap() = Some(held);
    assert!(ALL.set((checks, fresh, rounds)).is_ok());
}

/// The answer, and what it should be.
fn at(step: usize) -> (&'static Check, &'static Answer, usize, usize) {
    let (checks, fresh, rounds) = ALL.get().unwrap();
    let nth = step % checks.len();
    (&checks[nth], &fresh[nth], step / checks.len(), rounds * checks.len())
}

extern "C" fn step() {
    if LEFT_BEHIND.swap(true, Ordering::Relaxed) {
        return antt_facade::tell(false, "an earlier step left something behind");
    }
    antt_facade::wait_for_job();
    let step = DONE.load(Ordering::Relaxed);
    if std::fs::read_to_string(in_temp("job")).unwrap() != step.to_string() {
        return antt_facade::tell(false, "an old job");
    }
    let (check, _, round, _) = at(step);
    let held = LIBRARY.lock().unwrap().take();
    // In every other round a step takes over the project that the process began.
    let project = held.filter(|_| check.is_served && round % 2 == 1).unwrap_or_else(|| library(check));
    let (is_accepted, said) = answer(check, project, "held");
    antt_facade::tell(is_accepted, &said);
}

extern "C" fn compares() -> bool {
    static FROM_HELD: AtomicUsize = AtomicUsize::new(0);
    let done = DONE.fetch_add(1, Ordering::Relaxed);
    let (check, fresh, round, _) = at(done);
    let (last, from_held) = (antt_facade::last(), antt_facade::from_held());
    println!("round {round}: {}: accepted: {}, from what is held: {from_held}", check.what, last.is_ok());
    assert_eq!((last.is_ok(), last.said()), (fresh.0, &*fresh.1), "{}", check.what);
    // The first one of all finds nothing loaded.
    let is_served = check.is_served && done > 0;
    assert_eq!(from_held - FROM_HELD.swap(from_held, Ordering::Relaxed), usize::from(is_served), "{}", check.what);
    remembers_its_size(done + 1);
    if let Some(it) = MOVES.lock().unwrap().take() {
        it.unpark();
    }
    true
}

extern "C" fn has_more() -> bool {
    let done = DONE.load(Ordering::Relaxed);
    // A copy that is there already mustn't have looked for it.
    std::fs::write(in_temp("job"), done.to_string()).unwrap();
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

fn compare(checks: Vec<Check>, rounds: usize) {
    let all = checks.len() * rounds;
    begin(checks, rounds);
    let end = antt_facade::serve(step, compares, has_more);
    if cfg!(not(target_os = "linux")) {
        assert!(!end.has_run());
        println!("no session here: {}", end.said());
        return;
    }
    assert!(end.has_run(), "{}", end.said());
    assert_eq!(DONE.load(Ordering::Relaxed), all);
}

/// The steps end after so many, for this reason.
fn refused(why: &str, after: usize) {
    let end = antt_facade::serve(step, compares, has_more);
    println!("no copy: {}", end.said());
    assert!(!end.has_run());
    if cfg!(target_os = "linux") {
        assert!(end.said().contains(why));
        assert_eq!(DONE.load(Ordering::Relaxed), after);
    }
}
