// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: tests of tactics in a clause, `only` and suggested arithmetic proofs.

//! Generated data types, recursion and levels, as an author's file sees them.

use antt_facade::Error;
use antt_facade::Fields;
use antt_facade::Files;
use antt_facade::Module;
use antt_facade::Path;
use antt_facade::Preorder;
use antt_facade::Project;
use antt_facade::Term;

fn path(names: &[&str]) -> Path {
    let mut path = Path::default();
    names.iter().for_each(|name| path.push(name));
    path
}

fn own(item: &str) -> Term {
    Term::global(path(&["Own"]), item)
}

fn native(item: &str) -> Term {
    Term::global(path(&["Prim", "Native", "Nat"]), item)
}

fn call<const N: usize>(function: Term, arguments: [Term; N]) -> Term {
    arguments.into_iter().fold(function, Term::apply)
}

fn arrow(domain: Term, codomain: Term) -> Term {
    Term::pi("_", domain, codomain)
}

fn fields<const N: usize>(list: [(&str, Term); N]) -> Fields {
    let mut fields = Fields::default();
    list.into_iter()
        .for_each(|(name, term)| fields.push(name, term));
    fields
}

/// Checks the definitions, each a name, a type and a body, and a file that imports them as `Own`.
fn check(definitions: Vec<(&str, Term, Term)>, file: &str) -> Result<(), Error> {
    check_in(Module::default(), definitions, file)
}

const LOGIC: &str = "mod Logic {𝓁} where

pub record Setting : Type (𝓁 + 1) where
  pub Claim : Type 𝓁

abbrev pub Holds : ⦃S : Setting⦄ → Type 𝓁
Holds ⦃S⦄ = S.Claim

abbrev pub Small : Type 0
Small = Unit
";

fn check_in(
    mut module: Module,
    definitions: Vec<(&str, Term, Term)>,
    file: &str,
) -> Result<(), Error> {
    let mut logic = Files::default();
    logic.add("Lib.antt", LOGIC, 2);

    for (name, ty, body) in definitions {
        module.define(name, ty, body, false, 0);
    }
    let mut files = Files::default();
    files.add(
        "Lib.antt",
        &format!("use Own\nfrom Prim.Native.Nat use ℕ\n{file}\n"),
        1,
    );

    let mut project = Project::default();
    project.add_files(&path(&["Logic"]), logic);
    project.add_module(&path(&["Own"]), module);
    project.add_files(&path(&["User"]), files);

    let cache = format!(
        "antt-facade-{}-{:?}",
        std::process::id(),
        std::thread::current().id()
    );
    let cache = std::env::temp_dir().join(cache);
    let report = antt_facade::check(project, cache.to_str().unwrap(), 2);
    if report.is_accepted() {
        Ok(())
    } else {
        Err(report.error(0))
    }
}

#[test]
fn data_types_may_be_mutually_recursive() {
    let of_label = |name| call(own(name), [Term::Local(0)]);
    let data = |name, constructors| {
        (
            name,
            Term::pi("T", Term::Universe(0), Term::Universe(0)),
            Term::lambda("T", Term::Data(constructors)),
        )
    };

    let node = arrow(Term::Local(0), arrow(of_label("Forest"), of_label("Tree")));
    let more = arrow(
        of_label("Tree"),
        arrow(of_label("Forest"), of_label("Forest")),
    );

    // The first cites later ones, and shares a constructor's name with one of them.
    let definitions = vec![
        data(
            "Other",
            fields([("Node", arrow(of_label("Tree"), of_label("Other")))]),
        ),
        data("Tree", fields([("Node", node)])),
        data(
            "Forest",
            fields([("Empty", of_label("Forest")), ("More", more)]),
        ),
    ];
    check(
        definitions,
        "leaves : Own.Forest ℕ\nleaves = Own.More (Own.Tree.Node 7 Own.Empty) Own.Empty",
    )
    .unwrap();
}

#[test]
fn a_snippet_cannot_name_an_unnamed_variable() {
    let body = Term::lambda("_", Term::snippet("unnamed-variable", 4, 0, ""));
    let error = check(vec![("f", arrow(native("ℕ"), native("ℕ")), body)], "").unwrap_err();
    assert!(error.message().contains("not in scope"), "{error:?}");
}

#[test]
fn a_whole_folder_must_be_readable() {
    let mut project = Project::default();
    project.add_folder("Missing", "/missing");
    project.check_whole("Missing");
    assert!(!antt_facade::check(project, "/missing", 1).is_accepted());
}

#[test]
fn recursion_must_end() {
    let falsity = || Term::pi("A", Term::Universe(0), Term::Local(0));

    for definitions in [
        vec![("first", falsity(), own("first"))],
        vec![
            ("first", falsity(), own("second")),
            ("second", falsity(), own("first")),
        ],
    ] {
        let error = check(definitions, "").unwrap_err();
        assert_eq!(error.location_id(), 0, "{error:?}");
    }
}

#[test]
fn a_definition_by_cases_may_recur_on_a_part() {
    let with_call = |argument: Term| {
        let chain = fields([
            ("End", own("Chain")),
            ("More", arrow(own("Chain"), own("Chain"))),
        ]);
        let more = Term::lambda("rest", call(own("last"), [argument]));
        let cases = fields([("End", Term::Number(0)), ("More", more)]);
        let last = Term::cases(path(&["Own"]), cases);

        let definitions = vec![
            ("Chain", Term::Universe(0), Term::Data(chain)),
            ("last", arrow(own("Chain"), native("ℕ")), last),
        ];
        check(definitions, "")
    };

    with_call(Term::Local(0)).unwrap();
    with_call(call(own("More"), [Term::Local(0)])).unwrap_err();
}

#[test]
fn a_data_type_must_be_positive() {
    let bad = fields([("Bad-new", arrow(arrow(own("Bad"), own("Bad")), own("Bad")))]);
    let error = check(vec![("Bad", Term::Universe(0), Term::Data(bad))], "").unwrap_err();
    assert!(error.message().contains("positiv"), "{error:?}");
}

#[test]
fn a_text_writes_the_level_by_its_name() {
    let mut module = Module::default();
    module.take_level();
    module.open(path(&["Logic"]));
    module.use_module(path(&["Logic"]));

    // Nothing in the type of `Small` would determine its level.
    let logic = |item| Term::global(path(&["Logic"]), item);
    let definitions = vec![
        ("Cited", Term::Universe(0), logic("Small")),
        (
            "Written",
            Term::Universe(0),
            Term::snippet("Small {l} → Logic.Small {l}", 4, 0, "l"),
        ),
        (
            "Claim",
            Term::instance_pi("S", logic("Setting"), Term::UniverseAboveLevel(0)),
            arrow(own("Cited"), logic("Holds")),
        ),
    ];

    let file = "use Logic\nlarge : ⦃S : Logic.Setting {3}⦄ → Type 3\nlarge = Own.Claim {3}";
    check_in(module, definitions, file).unwrap();
}

#[test]
fn an_opened_fields_fields_show_through() {
    let declared = |name, list| (name, Term::Universe(0), Term::Declared(list));
    let definitions = vec![
        declared("Before", fields([("count", native("ℕ"))])),
        declared("After", fields([("before", Term::opened(own("Before")))])),
    ];
    check(
        definitions,
        "count : Own.After → ℕ\ncount after = after.count",
    )
    .unwrap();
}

#[test]
fn a_variable_is_the_innermost_of_its_name() {
    let ty = arrow(native("ℕ"), arrow(native("ℕ"), native("ℕ")));
    let body = Term::lambda("x", Term::lambda("x", Term::variable("x")));
    check(
        vec![("second", ty, body)],
        "same : Path ℕ (Own.second 1 2) 2\nsame = λ _. 2",
    )
    .unwrap();
}

#[test]
fn a_fingerprint_tells_modules_apart() {
    let fingerprint = |number| {
        let mut module = Module::default();
        module.define("it", native("ℕ"), Term::Number(number), false, 0);
        [0, 1, 2, 3].map(|index| module.fingerprint().word(index))
    };

    assert_eq!(fingerprint(1), fingerprint(1));
    for (one, two) in fingerprint(1).into_iter().zip(fingerprint(2)) {
        assert_ne!(one, two);
    }
}

#[test]
fn nodes_in_preorder_make_a_term() {
    let sent = |nodes: Vec<Term>| {
        let mut preorder = Preorder::default();
        nodes.into_iter().for_each(|node| preorder.push(node));

        let ty = Term::RecordType(fields([("a", native("ℕ")), ("b", native("ℕ"))]));
        let file = "same : Path ℕ Own.it.b 2\nsame = λ _. 2";
        check(vec![("it", ty, preorder.finish())], file)
    };
    let nodes = || {
        vec![
            Term::Record(fields([("a", Term::Missing), ("b", Term::Missing)])),
            Term::Number(0),
            Term::let_in("x", Term::Missing, Term::Missing),
            native("ℕ"),
            Term::Number(2),
        ]
    };

    sent(nodes()).unwrap();
    sent(nodes().into_iter().take(4).collect()).unwrap_err();
    sent(nodes().into_iter().chain(nodes()).collect()).unwrap_err();
}

#[test]
fn a_term_that_is_too_deep_is_refused() {
    let deep = (0..400_000).fold(Term::Number(0), |body, _| {
        Term::let_in("x", native("ℕ"), body)
    });
    let error = check(vec![("it", native("ℕ"), deep)], "").unwrap_err();
    assert!(error.message().contains("deep"), "{error:?}");
}

#[test]
fn an_unnamed_instance_binds_no_variable() {
    let setting = || Term::global(path(&["Logic"]), "Setting");
    let given = |ty| Term::InstancePi(String::new(), setting().into(), Box::new(ty));

    let identity = given(Term::pi(
        "A",
        Term::Universe(0),
        arrow(Term::Local(0), Term::Local(0)),
    ));
    let sort = given(Term::pi("A", Term::Universe(0), Term::Universe(0)));
    let definitions = vec![
        (
            "identity",
            identity,
            Term::lambda("A", Term::lambda("x", Term::Local(1))),
        ),
        (
            "Holder",
            sort,
            Term::lambda("A", Term::Declared(fields([("it", Term::Local(0))]))),
        ),
    ];

    let mut module = Module::default();
    module.take_level();
    check_in(module, definitions, "").unwrap();
}

#[test]
fn a_declarations_parameters_have_one_name_each() {
    let sort = Term::pi("A", Term::Universe(0), Term::Universe(0));
    let body = Term::lambda("B", Term::Declared(fields([("it", Term::Local(0))])));

    let error = check(vec![("Holder", sort, body)], "").unwrap_err();
    assert!(error.message().contains("lacks"), "{error:?}");
}

#[test]
fn only_names_are_passed_on() {
    let passing = |item, definitions| {
        let mut module = Module::default();
        module.pass_on(path(&["Logic"]), item);
        check_in(module, definitions, "").unwrap_err()
    };

    let impostor = vec![("Holds", Term::Universe(0), native("ℕ"))];
    for error in [
        passing("Setting.Claim", Vec::new()),
        passing("Holds", impostor),
    ] {
        assert!(error.message().contains("may only pass on"), "{error:?}");
    }
}

#[test]
fn a_hash_covers_the_length() {
    // This is the SHA-256 of eight zero bytes.
    let hash = "af5570f5a1810b7af78caf4bc70a660f0df51e42baf91d4de5b2328de0e83dfc";
    assert!(antt_facade::has_hash(b"", hash));
    assert!(!antt_facade::has_hash(&[0; 8], hash));
}

#[test]
fn a_snippet_calls_no_tactic() {
    for name in ["cc", "omega", "simp"] {
        for text in [name.to_string(), format!("Prim.{name}")] {
            let body = Term::lambda("i", Term::snippet(&text, 4, 0, ""));
            let error = check(vec![("f", arrow(native("ℕ"), native("ℕ")), body)], "").unwrap_err();
            let words = ["may not be called here", "not in scope"];
            assert!(words.iter().any(|it| error.message().contains(it)), "{text}: {error:?}");
        }
    }
}

#[test]
fn a_snippet_cannot_call_a_search_by_mistake() {
    let body = Term::lambda("i", Term::snippet("search i", 4, 0, ""));
    let error = check(vec![("f", arrow(native("ℕ"), native("ℕ")), body)], "").unwrap_err();
    assert!(error.message().contains("not in scope"), "{error:?}");
}

#[test]
fn nor_reach_one_by_a_path() {
    for text in ["Prim.search", "package.Prim.search", "«Prim».«search»"] {
        let body = Term::lambda("i", Term::snippet(text, 4, 0, ""));
        let error = check(vec![("f", arrow(native("ℕ"), native("ℕ")), body)], "").unwrap_err();
        assert!(error.message().contains("may not be called here"), "{error:?}");
    }
}

#[test]
fn a_global_keeps_the_level_that_it_was_exported_at() {
    let library = |text| {
        let mut files = Files::default();
        files.add("Lib.antt", text, 1);
        files
    };

    let mut module = Module::default();
    module.take_level();
    let setting = Term::global(path(&["Fixed"]), "Setting");
    module.define("It", Term::Universe(4), setting, false, 0);

    let mut project = Project::default();
    project.add_files(&path(&["Logic"]), library(LOGIC));
    project.add_files(&path(&["Fixed"]), library("pub from Logic {3} use Setting"));
    project.add_module(&path(&["Own"]), module);

    let cache = std::env::temp_dir().join(format!("antt-facade-{}-fixed", std::process::id()));
    assert!(antt_facade::check(project, cache.to_str().unwrap(), 1).is_accepted());
}

#[test]
fn a_withheld_name_means_only_a_variable() {
    let with = |body| {
        let mut module = Module::default();
        module.take_level();
        module.open(path(&["Logic"]));
        module.withhold(7, "Small");

        let other = Term::snippet("Small {l}", 4, 8, "l");
        check_in(
            module,
            vec![
                ("It", Term::Universe(0), body),
                ("Other", Term::Universe(0), other),
            ],
            "",
        )
    };

    let small = || Term::snippet("Small", 4, 7, "");
    with(Term::Let(
        "Small".to_string(),
        native("ℕ").into(),
        small().into(),
    ))
    .unwrap();

    let error = with(small()).unwrap_err();
    assert!(error.message().contains("not in scope"), "{error:?}");
}

#[test]
fn a_tactic_proves_only_what_is_true() {
    let prove = |tactic, low: u128, high: u128| {
        let claim = call(native("◌≤◌"), [Term::Number(low), Term::Number(high)]);
        let first = Term::tactic(tactic, Fields::default());
        let second = Term::tactic("grind_qf", Fields::default());
        let proof = Term::tactic("first_of", fields([("", first), ("", second)]));
        check(vec![("holds", claim, proof)], "")
    };

    prove("omega", 1, 2).unwrap();
    prove("omega", 2, 1).unwrap_err();
    assert!(prove("assume", 1, 2).unwrap_err().is_undefined());
}

#[test]
fn a_call_with_only_sees_its_list_alone() {
    let prove = |tactic, list| {
        let claim = || call(native("◌≤◌"), [Term::Number(1), Term::Local(0)]);
        let ty = Term::pi("n", native("ℕ"), arrow(claim(), claim()));
        let proof = Term::lambda("n", Term::lambda("known", Term::tactic(tactic, list)));
        check(vec![("holds", ty, proof)], "")
    };

    prove("grind_qf", Fields::default()).unwrap();
    prove("grind_qf only", Fields::default()).unwrap_err();
    prove("grind_qf only", fields([("", Term::Local(1))])).unwrap();
}

#[test]
fn a_case_binds_its_constructors_arguments() {
    let own = |name| Term::global(path(&["Own"]), name);
    let both = arrow(native("ℕ"), arrow(native("ℕ"), own("Two")));
    let two = Term::Data(fields([("Neither", own("Two")), ("Both", both)]));

    let second = Term::lambda("x", Term::lambda("y", Term::Local(1)));
    let cases = fields([("Neither", Term::Number(0)), ("Both", second)]);
    let definitions = vec![
        (
            "second",
            arrow(own("Two"), native("ℕ")),
            Term::cases(path(&["Own"]), cases),
        ),
        ("Two", Term::Universe(0), two),
    ];

    let file = "same : (P : ℕ → Type 0) → P (Own.second (Own.Both 1 2)) → P 2\nsame _ it = it";
    check(definitions, file).unwrap();
}

#[test]
fn a_term_keeps_its_last_node_however_many_it_has() {
    fn last_of(numbers: std::ops::Range<u128>) -> Term {
        let middle = numbers.start.midpoint(numbers.end);
        if middle == numbers.start {
            return Term::Number(middle);
        }
        let halves = [last_of(numbers.start..middle), last_of(middle..numbers.end)];
        call(own("second"), halves)
    }

    // An application and `second` come before the numbers.
    for nodes in [256, 257, 259, 65_536, 65_537, 65_539] {
        let is_accepted = |claimed| {
            let second = Term::lambda("x", Term::lambda("y", Term::Local(1)));
            let ty = arrow(native("ℕ"), arrow(native("ℕ"), native("ℕ")));
            let definitions = vec![
                ("second", ty, second),
                ("last", native("ℕ"), last_of(0..nodes - 2)),
            ];
            let file = format!("same : (P : ℕ → Type 0) → P Own.last → P {claimed}\nsame _ it = it");
            check(definitions, &file).is_ok()
        };
        assert!(is_accepted(nodes - 3) && !is_accepted(0), "{nodes}");
    }
}

fn arithmetic_folder() -> std::path::PathBuf {
    use std::sync::atomic::{AtomicUsize, Ordering};
    static NEXT: AtomicUsize = AtomicUsize::new(0);
    let folder = std::env::temp_dir().join(format!(
        "antt-arithmetic-{}-{}",
        std::process::id(),
        NEXT.fetch_add(1, Ordering::Relaxed)
    ));
    std::fs::create_dir(&folder).unwrap();
    folder
}

/// Each call has its own folder. An earlier check passes only the arithmetic proofs that it wrote.
fn arithmetic_proofs(
    suggestions: Option<&[u8]>,
    edited: u128,
    opaque: bool,
    exported: bool,
) -> antt_facade::Report {
    arithmetic_check(suggestions, edited, opaque, exported, None)
}

fn arithmetic_check(
    suggestions: Option<&[u8]>,
    edited: u128,
    opaque: bool,
    exported: bool,
    authored: Option<&str>,
) -> antt_facade::Report {
    let folder = arithmetic_folder();
    let answers = path(&["Rattle", "demo", "crate", "answers"]);
    let mut project = Project::default();
    if let Some(text) = authored {
        let mut files = Files::default();
        files.add("Lib.antt", text, 2);
        project.add_files(&path(&["Authored"]), files);
    }
    let mut module = Module::default();
    let claim = |k| call(native("◌≤◌"), [Term::Number(k), Term::Local(0)]);
    for (name, low, high) in [("stable", 10, 12), ("changed", edited, 5)] {
        let ty = Term::pi("n", native("ℕ"), arrow(claim(high), claim(low)));
        let call = Term::tactic("grind_qf", Fields::default());
        let second = Term::tactic("omega", Fields::default());
        let tactic = Term::tactic("first_of", fields([("", call), ("", second)]));
        let proof = Term::lambda("n", Term::lambda("known", tactic));
        module.define(name, ty, proof, opaque, 0);
    }
    if let Some(bytes) = suggestions {
        project.suggest_proofs(&answers, bytes);
    }
    project.add_module(&answers, module);
    let mut public = Module::default();
    public.define("number", native("ℕ"), Term::Number(edited), false, 1);
    project.add_module(&path(&["Public"]), public);
    project.export(&path(&["Public"]));
    if exported {
        project.export(&answers);
    }
    let report = antt_facade::check(project, folder.to_str().unwrap(), 2);
    std::fs::remove_dir_all(folder).unwrap();
    report
}

#[test]
fn suggestions_are_checked_on_the_new_questions() {
    let first = arithmetic_proofs(Some(&[]), 3, true, false);
    assert!(first.is_accepted(), "{:?}", first.error(0));
    let recorded = first.suggestions();
    let bytes = recorded.get(1).as_bytes();
    assert!(bytes.starts_with(b"rattled arithmetic 1\n"));
    assert!(recorded.get(1).lines().count() > 1, "{}", recorded.get(0));
    let after = arithmetic_proofs(Some(bytes), 4, true, false);
    let fresh = arithmetic_proofs(None, 4, true, false);
    assert!(fresh.is_accepted(), "{:?}", fresh.error(0));
    assert!(after.is_accepted(), "{:?}", after.error(0));
    assert_ne!(fresh.interface(), first.interface());
    assert_eq!(after.interface(), fresh.interface());
    let result = after.suggestions();
    assert!(!result.get(0).starts_with("arithmetic proofs used 0,"), "{}", result.get(0));
    assert!(result.get(0).contains("refused 0,"), "{}", result.get(0));
    assert!(!result.get(0).contains("unused 0,"), "{}", result.get(0));

    // The old question has a valid proof. The new one has none.
    let wrong = arithmetic_proofs(Some(bytes), 6, true, false);
    let clean = arithmetic_proofs(None, 6, true, false);
    assert!(!wrong.is_accepted() && !clean.is_accepted());
    assert_eq!(clean.error(0).message(), wrong.error(0).message());
    assert!(wrong.interface().is_empty() && wrong.suggestions().count() == 0);

    // Valid format and the right keys, yet every sum names a nonexistent row. The solver
    // must supply a new proof for each one and no reader can see the invalid one.
    let mut invalid = String::from("rattled arithmetic 1\n");
    for row in recorded.get(1).lines().skip(1) {
        invalid.push_str(&format!("{} 256\n", row.split_once(' ').unwrap().0));
    }
    let corrected = arithmetic_proofs(Some(invalid.as_bytes()), 3, true, false);
    assert!(corrected.is_accepted(), "{:?}", corrected.error(0));
    let result = corrected.suggestions();
    assert!(
        result.get(0).starts_with("arithmetic proofs used 0,"),
        "{}",
        result.get(0)
    );
    assert!(!result.get(0).contains("refused 0,"), "{}", result.get(0));
    assert_eq!(result.get(1).as_bytes(), bytes);
    assert_eq!(corrected.interface(), first.interface());

    // No suggestion goes to a transparent definition, or leaves as part of an interface.
    let transparent = arithmetic_proofs(Some(bytes), 3, false, false);
    assert!(transparent.is_accepted(), "{:?}", transparent.error(0));
    assert_eq!(transparent.suggestions().get(1), "rattled arithmetic 1\n");
    let visible = arithmetic_proofs(Some(bytes), 3, true, true);
    assert!(!visible.is_accepted());
    assert!(
        visible.error(0).message().contains("held back"),
        "{:?}",
        visible.error(0)
    );
    assert_eq!(visible.suggestions().count(), 0);
}

#[test]
fn suggestions_never_read_an_interface_or_source_as_proofs() {
    let plain = arithmetic_proofs(None, 3, true, false);
    assert!(plain.is_accepted(), "{:?}", plain.error(0));
    assert_eq!(plain.suggestions().count(), 0);
    for invalid in [
        plain.interface(),
        b"axiom pub wrong : 1 \xe2\x89\xa4 0\n",
        b"rattled arithmetic 1\nshort 1\n",
    ] {
        let report = arithmetic_proofs(Some(invalid), 3, true, false);
        assert!(!report.is_accepted());
        assert!(
            report
                .error(0)
                .message()
                .contains("not a file of arithmetic proofs")
        );
        assert_eq!(report.suggestions().count(), 0);
    }
}

#[test]
fn suggestions_require_a_fresh_check() {
    let folder = arithmetic_folder();
    let earlier = arithmetic_folder();
    let answers = path(&["Rattle", "demo", "crate", "answers"]);
    for cache in [false, true] {
        let mut project = Project::default();
        if cache {
            project.add_cache(earlier.to_str().unwrap());
        } else {
            std::fs::write(folder.join("previous"), b"kept").unwrap();
        }
        project.suggest_proofs(&answers, &[]);
        let report = antt_facade::check(project, folder.to_str().unwrap(), 1);
        assert!(!report.is_accepted());
        assert!(report.error(0).message().contains("empty folder and no earlier caches"));
        if !cache {
            assert_eq!(std::fs::read(folder.join("previous")).unwrap(), b"kept");
            std::fs::remove_file(folder.join("previous")).unwrap();
        }
    }
    std::fs::remove_dir(folder).unwrap();
    std::fs::remove_dir(earlier).unwrap();
}

#[test]
fn suggestions_cannot_authorize_a_new_axiom() {
    let first = arithmetic_proofs(Some(&[]), 3, true, false);
    assert!(first.is_accepted(), "{:?}", first.error(0));
    let recorded = first.suggestions();
    let bytes = recorded.get(1).as_bytes();
    let axiom = Some("axiom pub extra : ⊥\n");
    let fresh = arithmetic_check(None, 3, true, false, axiom);
    let offered = arithmetic_check(Some(bytes), 3, true, false, axiom);
    assert!(!fresh.is_accepted() && !offered.is_accepted());
    assert!(fresh.error(0).message().contains("Authored.extra"), "{:?}", fresh.error(0));
    assert_eq!(offered.error(0).message(), fresh.error(0).message());
    assert!(offered.interface().is_empty() && offered.suggestions().count() == 0);
}

#[test]
fn suggestions_check_the_logic_from_its_texts() {
    let source = arithmetic_folder();
    let prior = arithmetic_folder();
    let text = "axiom pub given : Unit {0}\n";
    std::fs::write(source.join("Lib.antt"), text).unwrap();
    let logic = || {
        let mut project = Project::default();
        project.add_folder("Selected", source.to_str().unwrap());
        project.hold_folder("Selected", "Lib.antt", format!("{text}\0").as_bytes());
        project.accept_axiom("Selected.given");
        project
    };
    let mut project = logic();
    project.check_whole("Selected");
    let report = antt_facade::check(project, prior.to_str().unwrap(), 2);
    assert!(report.is_accepted(), "{:?}", report.error(0));

    // The ordinary theorem step takes the logic step's results. With suggestions the same
    // records must come from this step's own check of the current texts.
    let theorem = |with_suggestions: bool| {
        let folder = arithmetic_folder();
        let mut project = logic();
        if with_suggestions {
            project.check_whole("Selected");
            let answers = path(&["Rattle", "demo", "crate", "answers"]);
            project.suggest_proofs(&answers, &[]);
        } else {
            project.add_cache(prior.to_str().unwrap());
        }
        let mut files = Files::default();
        files.add("Lib.antt", "from Selected use given\npub it : Unit {0}\nit = given\n", 0);
        project.add_files(&path(&["Authored"]), files);
        project.export(&path(&["Authored"]));
        let report = antt_facade::check(project, folder.to_str().unwrap(), 2);
        std::fs::remove_dir_all(folder).unwrap();
        assert!(report.is_accepted(), "{:?}", report.error(0));
        report.interface().to_vec()
    };
    let expected = theorem(false);
    std::fs::remove_dir_all(&prior).unwrap();
    let actual = theorem(true);
    assert_eq!(actual, expected);
    std::fs::remove_dir_all(source).unwrap();
}
