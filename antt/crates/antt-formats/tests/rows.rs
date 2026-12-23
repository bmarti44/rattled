// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: shortened.

//! A number past `u32::MAX` in a row is refused, not kept to its low 32 bits, and a fixity is only what `Fixity::json` writes.

use antt_formats::rows::{Assoc, Declared, Derived, Fixity, Global, Interface, Object};
use serde_json::{Value, json};

/// The least number past `u32::MAX`.
const PAST: u64 = u32::MAX as u64 + 1;

fn global(kernel: Value, block: Value) -> Result<Global, String> {
    Global::of_json(&json!({
        "name": "g", "kernel": kernel, "set": [], "axiom": false, "levels": [], "telescope": [],
        "determined": [], "module": block, "unfoldable": false, "private": false, "pattern": false,
    }))
}

fn derived(sort: u64, ap: u64, tails: u64) -> Result<Derived, String> {
    Derived::of_json(&json!({
        "data": "D", "sort": sort, "ap": [[ap, "c"]], "tails": [[tails, []]], "levels": [], "kappa": "k",
    }))
}

fn past<T>(read: Result<T, String>) {
    let why = read.err().expect("a number past u32::MAX was read");
    assert!(why.contains("is past u32::MAX"), "{why}");
}

#[test]
fn a_number_past_u32_max_is_refused() {
    past(Fixity::of_json(&json!(["left", PAST])));
    let field = |index| json!({"field": 0, "index": index, "fixity": null, "pub": true});
    past(Declared::of_json(
        &json!({"name": "f", "kind": field(PAST)}),
    ));
    past(global(json!({"sort": PAST, "data": "D"}), json!([])));
    past(global(json!({"con": PAST, "data": "D"}), json!([])));
    for block in [[PAST, 0, 0], [0, PAST, 0], [0, 0, PAST]] {
        past(global(json!({"def": "x"}), json!([block])));
    }
    past(derived(PAST, 0, 0));
    past(derived(0, PAST, 0));
    past(derived(0, 0, PAST));
    let takes = |n: Value| {
        Interface::of_json(&json!({
            "globals": [], "exports": [], "uses": [], "modules": [], "derived": [], "takes": n,
        }))
    };
    past(takes(json!(PAST)));

    assert!(global(json!({"def": "x"}), json!([[0, 0, u32::MAX]])).is_ok());
    assert!(derived(PAST - 1, 0, 0).is_ok());
    assert_eq!(takes(json!(null)).unwrap().takes, 0);
    assert_eq!(takes(json!(u32::MAX)).unwrap().takes, u32::MAX);
}

#[test]
fn a_fixity_that_no_writer_makes_is_refused() {
    for other in [json!(["sideways", 3]), json!("left"), json!(["left"])] {
        assert!(Fixity::of_json(&other).is_err(), "{other}");
    }
    assert_eq!(Fixity::of_json(&json!(null)).unwrap(), None);
    for assoc in [Assoc::Left, Assoc::Right, Assoc::Non] {
        let level = u32::MAX;
        let fixity = Fixity { assoc, level };
        assert_eq!(Fixity::of_json(&fixity.json()).unwrap(), Some(fixity));
    }
}

/// Whoever loads an interface refuses one that has a row for an item of another module, and asks this list which items those are.
#[test]
fn a_row_of_each_kind_names_its_item() {
    let kernel = [
        json!({"def": "M.d"}),
        json!({"sealed": "M.s"}),
        json!({"fieldfn": "M.f"}),
        json!({"sort": 0, "data": "M.D"}),
        json!({"con": 0, "data": "M.C"}),
        json!({"record": "M.R"}),
    ];
    let rows = Vec::from_iter(kernel.iter().map(|it| json!({"kernel": it})));
    let object = json!({"globals": rows, "derived": [{"data": "M.E"}]});
    let named = Vec::from_iter(Object(&object).items_named());
    assert_eq!(named, ["M.d", "M.s", "M.f", "M.D", "M.C", "M.R", "M.E"]);
}
