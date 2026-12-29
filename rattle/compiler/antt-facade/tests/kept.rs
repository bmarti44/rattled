// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Definitions that a host keeps from one check to the next.

use antt_facade::Fields;
use antt_facade::Kept;
use antt_facade::Level;
use antt_facade::Module;
use antt_facade::NO_LOCATION;
use antt_facade::Parts;
use antt_facade::Path;
use antt_facade::Project;
use antt_facade::Signature;
use antt_facade::Term;

const COUNT: u32 = 12;

fn path(name: &str) -> Path {
    let mut path = Path::default();
    path.push(name);
    path
}

/// Neighbors differ in what they import, in their signatures and in how their terms say it.
fn define(module: &mut Module, number: u32, location_id: u32) {
    let from = path(&format!("Library{}", number % 5));
    let mut fields = Fields::default();
    fields.push("a", Term::number(number.into(), 0));
    // The bodies of these two name a further level.
    let is_with_level = number % 4 == 3 && number > 3;
    let mut level = Level::number(number);
    if is_with_level {
        level.raise_to_further(0, 1);
    }
    let body = match number % 4 {
        0 => Term::tactic("auto", fields),
        1 => Term::apply(Term::global(from.clone(), "f"), Term::global(from.clone(), "f")),
        2 => Term::lambda("x", Term::project(Term::Record(fields), "a")),
        _ if number == 11 => Term::UniverseAt(level),
        _ => Term::LevelNumber(level),
    };

    let mut signature = Signature::above(Level::number(number % 2));
    if is_with_level {
        signature.push("m", 1, Level::number(0));
    }
    module.set_signature(signature);
    module.define(&format!("n{number}"), Term::global(from, "T"), body, number % 3 == 0, location_id);
}

fn words(module: &Module) -> [u64; 4] {
    [0, 1, 2, 3].map(|index| module.fingerprint().word(index))
}

fn location(number: u32, first: u32) -> u32 {
    if number % 5 == 0 { NO_LOCATION } else { first + number }
}

/// As a thread of the first check keeps them, while it builds its part.
fn kept_in_a_part() -> Vec<Kept> {
    let module = Module::default();
    let parts = Parts::of(&module, COUNT as usize);
    let (mut part, mut all) = (parts.begin(), Vec::new());
    for number in 0..COUNT {
        define(&mut part, number, location(number, 0));
        all.push(part.keep_last());
    }
    parts.finish(0, part, COUNT);
    all
}

#[test]
fn a_kept_definition_makes_the_module_that_a_sent_one_would() {
    let all = kept_in_a_part();
    assert!(all.iter().all(|it| !it.is_empty()));

    // The first check's module is gone, and the places have moved. One is sent anew, and one is left out.
    let (mut anew, mut again) = (Module::default(), Module::default());
    for number in 0..COUNT {
        if number == 3 {
            continue;
        }
        define(&mut anew, number, location(number, 40));
        if number == 5 {
            define(&mut again, number, location(number, 40));
        } else {
            all[number as usize].define_in(&mut again, location(number, 40));
        }
    }
    assert_eq!(words(&anew), words(&again));

    // One that was kept from a kept one is the same too.
    let mut third = Module::default();
    for number in (0..COUNT).filter(|it| *it != 3) {
        let mut module = Module::default();
        all[number as usize].define_in(&mut module, NO_LOCATION);
        module.keep_last().define_in(&mut third, location(number, 40));
    }
    assert_eq!(words(&anew), words(&third));
}

/// Each import alone, since the modules above have so many that one too few might not show.
#[test]
fn a_kept_definition_brings_what_it_needs() {
    for (number, kept) in (0..COUNT).zip(kept_in_a_part()) {
        let (mut anew, mut again) = (Module::default(), Module::default());
        define(&mut anew, number, 9);
        kept.define_in(&mut again, 9);
        assert_eq!(words(&anew), words(&again), "n{number}");
    }
}

fn is_accepted(module: Module, name: &str) -> bool {
    let mut project = Project::default();
    project.add_module(&path("Host"), module);
    let cache = std::env::temp_dir().join(format!("antt-facade-kept-{}-{name}", std::process::id()));
    antt_facade::check(project, cache.to_str().unwrap(), 1).is_accepted()
}

/// Defines `n : Type 1`, as `Type 0` or as something else.
fn module_with(body: Term) -> Module {
    let mut module = Module::default();
    module.define("n", Term::Universe(1), body, false, NO_LOCATION);
    module
}

#[test]
fn antt_checks_a_kept_definition_like_any_other() {
    for (body, is_right) in [(Term::Universe(0), true), (Term::Universe(1), false)] {
        let (first, mut again) = (module_with(body), Module::default());
        first.keep_last().define_in(&mut again, NO_LOCATION);
        assert_eq!(is_accepted(first, "first"), is_right);
        assert_eq!(is_accepted(again, "again"), is_right);
    }
}

#[test]
fn what_cannot_be_kept_is_empty_and_no_module_takes_it() {
    let with_snippet = module_with(Term::snippet("Type 0", 0, NO_LOCATION, ""));
    for kept in [Module::default().keep_last(), with_snippet.keep_last()] {
        assert!(kept.is_empty());
        let mut module = module_with(Term::Universe(0));
        kept.define_in(&mut module, NO_LOCATION);
        assert!(!is_accepted(module, "empty"));
    }
}

#[test]
fn a_kept_definition_is_compared_by_all_that_antt_gets() {
    let (all, again) = (kept_in_a_part(), kept_in_a_part());
    for (one, first) in all.iter().enumerate() {
        for (other, second) in again.iter().enumerate() {
            assert_eq!(first.is_same_as(second), one == other, "{one} and {other}");
        }
    }

    // Each of these differs from the first in one thing, but the last only in its place.
    let kept = |name: &str, value: u64, opaque: bool, least: u32, location_id: u32| {
        let mut module = Module::default();
        module.set_signature(Signature::above(Level::number(least)));
        let ty = Term::global(path("Library"), "T");
        module.define(name, ty, Term::number(value, 0), opaque, location_id);
        module.keep_last()
    };
    let first = kept("f-goal", 1, true, 0, NO_LOCATION);
    assert!(!first.is_same_as(&kept("f-goals", 1, true, 0, NO_LOCATION)));
    assert!(!first.is_same_as(&kept("f-goal", 2, true, 0, NO_LOCATION)));
    assert!(!first.is_same_as(&kept("f-goal", 1, false, 0, NO_LOCATION)));
    assert!(!first.is_same_as(&kept("f-goal", 1, true, 1, NO_LOCATION)));
    assert!(first.is_same_as(&kept("f-goal", 1, true, 0, 7)));

    let cited = first.cited_names();
    assert_eq!((cited.count(), cited.get(0)), (1, "T"));
}
