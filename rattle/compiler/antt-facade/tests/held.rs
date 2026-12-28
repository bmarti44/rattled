// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A process that holds the library gives each check the answer that a fresh one gives.
//!
//! All fresh answers come first, from this process before it holds anything. Then the same checks run in an order in which each
//! could profit from the one before it, if they weren't apart.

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
    /// Whether what is held has to be enough for it.
    is_served: bool,
}

fn answer(name: &str, check: &Check<'_>, cache: &str) -> Answer {
    let (mut project, mut path) = <(Project, Path)>::default();
    path.push(name);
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
    let check = Check { what: "below", below: Vec::new(), files: &[("Lib.antt", &text)], axiom: None, is_served: false };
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

fn main() {
    let (two, one, beside) = (below("Below", 2), below("Below", 1), below("Beside", 2));
    let check = |what, files, is_served| Check { what, below: vec![&two[..]], files, axiom: None, is_served };
    let checks = [
        check("plain", &[("Lib.antt", PLAIN)], false),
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
    let fresh = Vec::from_iter(checks.iter().enumerate().map(|(nth, it)| answer("Own", it, &format!("fresh-{nth}"))));
    let accepted = |all: &[Answer]| Vec::from_iter(all.iter().map(|it| it.0));
    let expected = [
        true, true, false, false, false, true, false, true, false, true, false, true, false, true, false, true,
    ];
    assert_eq!(accepted(&fresh), expected, "{:#?}", fresh.iter().map(|it| &it.2).collect::<Vec<_>>());

    if !antt_facade::hold(0) {
        assert!(cfg!(not(target_os = "linux")));
        println!("this system makes no copies of a process");
        return;
    }
    // The second round finds the files that the first one left, which is what an edit finds.
    for (round, cache) in ["held", "held"].iter().enumerate() {
        for (nth, (check, fresh)) in checks.iter().zip(&fresh).enumerate() {
            let before = antt_facade::answered_from_held();
            let held = answer("Own", check, cache);
            let was_served = antt_facade::answered_from_held() > before;
            println!("round {round}: {}: accepted: {}, from what is held: {was_served}", check.what, held.0);
            assert_eq!(held.2, fresh.2, "{}", check.what);
            assert!(held.0 == fresh.0 && held.1 == fresh.1, "{}", check.what);
            assert_eq!(was_served, check.is_served || (round, nth) == (1, 0), "{}", check.what);
        }
    }
}
