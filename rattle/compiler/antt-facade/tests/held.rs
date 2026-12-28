// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A process that holds the library gives each check the answer that a fresh one gives.
//!
//! All fresh answers come first, from this process before it holds anything. Then the same checks run in an order in which each
//! could profit from the one before it, if they weren't apart.
//!
//! A process does that once, so this one starts itself again for each set of threads that a process may have.

use std::process::Command;
use std::sync::atomic::AtomicBool;
use std::sync::atomic::Ordering;

use antt_facade::Files;
use antt_facade::Path;
use antt_facade::Project;

const LEM: &str = "Prim.Axiom.lem";

/// Accepted or not, the interface, and each error in full.
type Answer = (bool, Vec<u8>, Vec<String>);

/// One library over the interfaces of others.
struct Check<'a> {
    what: &'static str,
    below: Vec<&'a [u8]>,
    files: &'a [(&'a str, &'a str)],
    axiom: Option<&'static str>,
    /// The text of a folder's library `Logic`, which is written there first.
    logic: Option<&'a str>,
    /// Whether what is held has to be enough for it.
    is_served: bool,
}

fn answer(name: &str, check: &Check<'_>, cache: &str) -> Answer {
    let (mut project, mut path) = <(Project, Path)>::default();
    path.push(name);
    if let Some(text) = check.logic {
        let folder = std::env::temp_dir().join(format!("antt-held-{}-logic", std::process::id()));
        std::fs::create_dir_all(&folder).unwrap();
        std::fs::write(folder.join("Lib.antt"), text).unwrap();
        project.add_folder("Logic", folder.to_str().unwrap());
        project.hold_folder("Logic", "Lib.antt", format!("{text}\0").as_bytes());
    }
    check.below.iter().for_each(|it| project.add_interface(it));
    let mut files = Files::default();
    for (location, (file, text)) in check.files.iter().enumerate() {
        files.add(file, text, location as u32);
    }
    project.add_files(&path, files);
    project.export(&path);
    check.axiom.iter().for_each(|it| project.accept_axiom(it));

    let cache = std::env::temp_dir().join(format!("antt-held-{}-{cache}", std::process::id()));
    let report = antt_facade::check(project, cache.to_str().unwrap(), 2);
    if report.is_accepted() {
        return (true, report.interface().to_vec(), Vec::new());
    }
    let errors = (0..report.error_count()).map(|it| format!("{:?}", report.error(it)));
    (false, Vec::new(), errors.collect())
}

fn below(name: &str, limit: usize) -> Vec<u8> {
    let text = format!(
        "from Prim.Native.Nat use ℕ, ◌≤◌\npub limit : ℕ\nlimit = {limit}\npub law : limit ≤ {limit}\nunfolding limit\nlaw = omega\n"
    );
    let check = Check { what: "below", below: Vec::new(), files: &[("Lib.antt", &text)], axiom: None, logic: None, is_served: false };
    let (is_accepted, interface, errors) = answer(name, &check, &format!("{name}-{limit}"));
    assert!(is_accepted, "{errors:?}");
    interface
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

const THREADS: &str = "HELD_TEST_THREADS";

fn main() {
    let Ok(threads) = std::env::var(THREADS) else {
        for threads in ["the first alone", "a second", "a third", "a first that moves", "a folder"] {
            println!("== {threads}");
            let own = std::env::current_exe().unwrap();
            assert!(Command::new(own).env(THREADS, threads).status().unwrap().success(), "{threads}");
        }
        return;
    };
    static HAS_BEGUN: AtomicBool = AtomicBool::new(false);
    match threads.as_str() {
        "the first alone" => all_checks(true, || {}),
        "a folder" => checks_of_a_folder(),
        // As in the compiler.
        "a second" => std::thread::spawn(|| all_checks(true, || {})).join().unwrap(),
        "a third" => {
            std::thread::spawn(|| {
                loop {
                    std::thread::park();
                }
            });
            all_checks(false, || {});
        }
        _ => {
            let first = std::thread::current();
            let begins = move || {
                HAS_BEGUN.store(true, Ordering::SeqCst);
                first.unpark();
            };
            let second = std::thread::spawn(|| all_checks(false, begins));
            while !HAS_BEGUN.load(Ordering::SeqCst) {
                std::thread::park();
            }
            second.join().unwrap();
        }
    }
}

/// `then` runs once the process holds. If there can be copies, each check has to come from one, and otherwise none may.
fn all_checks(has_copies: bool, then: impl FnOnce()) {
    let (two, one, beside) = (below("Below", 2), below("Below", 1), below("Beside", 2));
    let check = |what, files, is_served| Check { what, below: vec![&two[..]], files, axiom: None, logic: None, is_served };
    let checks = [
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
        Check { below: vec![&one[..]], ..check("a lower library that says less", &[("Lib.antt", FAILS)], false) },
        check("the first lower library again", &[("Lib.antt", FAILS)], true),
        Check { below: vec![&two[..], &beside[..]], ..check("one more lower library", &[("Lib.antt", PLAIN)], false) },
        Check { below: Vec::new(), ..check("no lower library", &[("Lib.antt", PLAIN)], false) },
        check("plain again", &[("Lib.antt", PLAIN)], true),
    ];
    let expected = [
        true, false, true, true, false, false, false, true, false, true, false, true, false, true, false, true, false, true,
    ];
    compare(&checks, &expected, has_copies, then);
}

/// A folder's library changes between two checks, and back.
fn checks_of_a_folder() {
    let limit = |it| format!("from Prim.Native.Nat use ℕ\nabbrev pub limit : ℕ\nlimit = {it}\n");
    let (one, two) = (limit(1), limit(2));
    let more = format!("{one}pub more : ℕ\nmore = 3\n");
    let own = "from Logic use limit\nfrom Prim.Native.Nat use ◌≤◌\npub is_small : limit ≤ 1\nis_small = omega\n";
    let by_more = "from Logic use more\nfrom Prim.Native.Nat use ℕ\npub same : ℕ\nsame = more\n";
    let check = |what, text, logic, is_served| Check {
        what,
        below: Vec::new(),
        files: text,
        axiom: None,
        logic: Some(logic),
        is_served,
    };
    let (own, by_more) = ([("Lib.antt", own)], [("Lib.antt", by_more)]);
    let checks = [
        check("over a folder", &own[..], &one[..], false),
        check("over it again", &own, &one, true),
        check("over a folder where that is false", &own, &two, false),
        check("uses what the folder lacks", &by_more, &one, true),
        check("uses what the folder has now", &by_more, &more, false),
        check("over the first folder", &own, &one, true),
    ];
    compare(&checks, &[true, true, false, false, true, true], true, || {});
}

fn compare(checks: &[Check<'_>], expected: &[bool], has_copies: bool, then: impl FnOnce()) {
    let fresh = Vec::from_iter(checks.iter().enumerate().map(|(nth, it)| answer("Own", it, &format!("fresh-{nth}"))));
    let accepted = |all: &[Answer]| Vec::from_iter(all.iter().map(|it| it.0));
    assert_eq!(accepted(&fresh), expected, "{:#?}", fresh.iter().map(|it| &it.2).collect::<Vec<_>>());

    if !antt_facade::hold() {
        assert!(cfg!(not(target_os = "linux")));
        println!("this system makes no copies of a process");
        return;
    }
    then();
    // The second round finds the files that the first one left, which is what an edit finds.
    for round in 0..if has_copies { 2 } else { 1 } {
        for (nth, (check, fresh)) in checks.iter().zip(&fresh).enumerate() {
            // Without a copy each one waits a while for the threads to end.
            if !has_copies && nth == 4 {
                break;
            }
            let before = antt_facade::answered();
            let held = answer("Own", check, "held");
            let (by_copies, from_held) = antt_facade::answered();
            println!("round {round}: {}: accepted: {}, copies: {by_copies}, from what is held: {from_held}", check.what, held.0);
            assert_eq!(held.2, fresh.2, "{}", check.what);
            assert!(held.0 == fresh.0 && held.1 == fresh.1, "{}", check.what);
            assert_eq!(by_copies - before.0, usize::from(has_copies), "{}", check.what);
            let is_served = has_copies && (check.is_served || (round, nth) == (1, 0));
            assert_eq!(from_held - before.1, usize::from(is_served), "{}", check.what);
        }
    }
}
