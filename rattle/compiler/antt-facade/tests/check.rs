// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: tests of how a contract's text is read, of a variable's name,
// of a tactic in `lemmas/`, of names with two meanings, and of how a false goal is reported.

//! A build in three steps: the first states a claim, the second proves it, and the last uses it.

use antt_facade::Error;
use antt_facade::Fields;
use antt_facade::Files;
use antt_facade::Module;
use antt_facade::NO_LOCATION;
use antt_facade::Path;
use antt_facade::Project;
use antt_facade::Term;

const CLAIM: u32 = 0;
const PROOF_FILE: u32 = 1;
const THEOREM: u32 = 2;

fn path(names: &[&str]) -> Path {
    let mut path = Path::default();
    names.iter().for_each(|name| path.push(name));
    path
}

/// Checks `project` in a cache that belongs to this test and step. It gives the first error.
fn check(project: Project, step: &str) -> Result<Vec<u8>, Error> {
    let test = format!(
        "antt-facade-{}-{:?}",
        std::process::id(),
        std::thread::current().id()
    );
    let cache = std::env::temp_dir().join(test).join(step);

    let report = antt_facade::check(project, cache.to_str().unwrap(), 2);
    if report.is_accepted() {
        return Ok(report.interface().to_vec());
    }
    Err(report.error(0))
}

/// Exports `Host.claims.claim = (n : ℕ) → text`.
fn state(text: &str) -> Result<Vec<u8>, Error> {
    let (names, claims) = (path(&["Host", "names"]), path(&["Host", "claims"]));

    let mut files = Files::default();
    let lines = "pub from Prim.Native.Nat use ℕ, ◌+◌, ◌≤◌\n";
    files.add("Lib.antt", lines, NO_LOCATION);

    let mut module = Module::default();
    module.open(names.clone());
    let ty = Term::snippet("Type 0", 0, NO_LOCATION, "");
    let domain = Term::global(names.clone(), "ℕ");
    let claim = Term::pi("n", domain, Term::snippet(text, 8, CLAIM, ""));
    module.define("claim", ty, claim, false, NO_LOCATION);

    let mut project = Project::default();
    project.add_files(&names, files);
    project.add_module(&claims, module);
    project.export(&claims);
    check(project, "claims")
}

/// Exports `library.theorem`, whose proof is in a file that ends with `text`.
fn prove(library: &str, claims: &[u8], text: &str) -> Result<Vec<u8>, Error> {
    let (proofs, theorems) = (path(&[library, "proofs"]), path(&[library, "theorems"]));

    let mut files = Files::default();
    files.add(
        "Lib.antt",
        &format!("from Host.claims use claim\n{text}\n"),
        PROOF_FILE,
    );

    let mut module = Module::default();
    let claim = Term::global(path(&["Host", "claims"]), "claim");
    let proof = Term::global(proofs.clone(), "proof");
    module.define("theorem", claim, proof, true, THEOREM);

    let mut project = Project::default();
    project.add_interface(claims);
    project.add_files(&proofs, files);
    project.add_module(&theorems, module);
    project.export(&theorems);
    check(project, library)
}

/// Restates `First`'s theorem as the claim in `claims`.
fn restate(claims: &[u8], theorem: &[u8]) -> Result<Vec<u8>, Error> {
    let mut module = Module::default();
    let claim = Term::global(path(&["Host", "claims"]), "claim");
    let proof = Term::global(path(&["First", "theorems"]), "theorem");
    module.define("again", claim, proof, true, NO_LOCATION);

    let mut project = Project::default();
    project.add_interface(claims);
    project.add_interface(theorem);
    project.add_module(&path(&["Last"]), module);
    check(project, "last")
}

const BY_OMEGA: &str = "pub proof : claim\nproof = omega";

#[test]
fn accepts_a_true_claim() {
    let claims = state("n ≤ n + 1").unwrap();
    let theorem = prove("First", &claims, BY_OMEGA).unwrap();
    restate(&claims, &theorem).unwrap();
}

#[test]
fn rejects_a_claim_that_became_false() {
    prove("First", &state("n ≤ n + 1").unwrap(), BY_OMEGA).unwrap();

    let error = prove("First", &state("n + 1 ≤ n").unwrap(), BY_OMEGA).unwrap_err();
    assert_eq!(error.location_id(), PROOF_FILE);
}

#[test]
fn places_an_error_within_its_snippet() {
    let error = state("n + m ≤ n").unwrap_err();
    assert_eq!(
        (error.location_id(), error.start(), error.end()),
        (CLAIM, 4, 5)
    );
}

#[test]
fn blames_a_snippet_for_an_open_level() {
    let names = path(&["Host", "names"]);
    let open = || Term::snippet("Unit", 0, CLAIM, "");
    let lowered = Term::apply(Term::global(names.clone(), "Lowered"), open());
    let mut fields = Fields::default();
    fields.push("first", Term::snippet("Unit {0}", 0, PROOF_FILE, ""));
    fields.push("second", open());

    for (body, expected) in [
        (open(), CLAIM),
        (lowered, CLAIM),
        (Term::RecordType(fields), THEOREM),
    ] {
        let mut files = Files::default();
        let lines = "abbrev pub Lowered {κ} : Type κ → Type 0\nLowered _ = Unit {0}\n";
        files.add("Lib.antt", lines, NO_LOCATION);

        let mut module = Module::default();
        module.define("claim", Term::universe_of_body(), body, false, THEOREM);
        let mut project = Project::default();
        project.add_files(&names, files);
        project.add_module(&path(&["Host", "claims"]), module);

        let error = check(project, "levels").unwrap_err();
        assert!(error.message().contains("level open"), "{error:?}");
        assert_eq!(error.location_id(), expected);
    }
}

#[test]
fn says_first_for_which_values_a_goal_is_false() {
    let refusal = |claim: &str, text: &str| {
        let error = prove("First", &state(claim).unwrap(), text).unwrap_err();
        let message = error.message().to_string();
        assert!(message.contains("`grind_qf`: the goal does not follow"), "{message}");
        // The author wrote this call, and can do that.
        assert!(message.contains("bring in a hypothesis"), "{message}");
        message
    };
    for tactic in ["grind_qf", "first_of (grind_qf, grind)"] {
        let message = refusal("n ≤ 2", &format!("pub proof : claim\nproof n = {tactic}"));
        assert!(message.starts_with("the goal is false for n = 3\n"), "{message}");
    }

    // A goal's facts are the fields of `known`. Two variables may share a name.
    for (fact, expected) in [
        ("known.args.low ≤ known.loop-i.i", ["low = 1", " i = 0"]),
        ("known.args.i ≤ known.loop-i.i", ["args.i = 1", "loop-i.i = 0"]),
    ] {
        let text = format!(
            "from Prim.Native.Nat use ℕ, ◌≤◌
fact : (known : record {{args : record {{low : ℕ; i : ℕ}}; loop-i : record {{i : ℕ}}}}) → {fact}
fact known = grind_qf
{BY_OMEGA}"
        );
        let message = refusal("n ≤ n + 1", &text);
        let first = message.lines().next().unwrap();
        assert!(first.starts_with("the goal is false for ") && !first.contains("known"), "{message}");
        assert!(expected.iter().all(|it| first.contains(it)), "{message}");
        assert!(!first.contains("others"), "{message}");
    }

    // antt shows at most 24 of them.
    let names = Vec::from_iter((0..30).map(|i| format!("x{i}")));
    let text = format!(
        "from Prim.Native.Nat use ℕ, ◌+◌, ◌≤◌\nfact : ({} : ℕ) → {} ≤ 2\nfact {} = grind_qf\n{BY_OMEGA}",
        names.join(" "),
        names.join(" + "),
        names.join(" ")
    );
    let message = refusal("n ≤ n + 1", &text);
    assert!(message.lines().next().unwrap().ends_with(", and others"), "{message}");
}

#[test]
fn reports_a_missing_item_at_the_definition_that_cites_it() {
    let error = prove("First", &state("n ≤ n").unwrap(), "").unwrap_err();
    assert!(error.is_undefined());
    assert_eq!(error.location_id(), THEOREM);
}

#[test]
fn rejects_holes_axioms_and_circular_proofs() {
    let claims = state("n + 1 ≤ n").unwrap();

    for (text, expected) in [
        (
            "pub proof : claim\nproof n = ?",
            "this hole needs `n + 1 ≤ n",
        ),
        ("pub proof : claim\nproof n = {! n !}", "doesn't fit"),
        ("pub proof : claim\nproof = _", "can't infer"),
        ("axiom pub proof : claim", "axiom"),
        ("pub from First.theorems use theorem as proof", "not found"),
    ] {
        // The second check finds the first one's work in the cache.
        for _ in 0..2 {
            let error = prove("First", &claims, text).unwrap_err();
            assert!(error.message().contains(expected), "{error:?}");
            assert_eq!(error.location_id(), PROOF_FILE);
        }
    }
}

#[test]
fn rejects_interfaces_from_different_builds() {
    let claims = state("n ≤ n + 1").unwrap();
    let theorem = prove("First", &claims, BY_OMEGA).unwrap();
    restate(&claims, &theorem).unwrap();

    let error = restate(&state("n + 1 ≤ n").unwrap(), &theorem).unwrap_err();
    assert!(error.message().contains("one build"), "{error:?}");
}

/// Checks `text` as a snippet for a number, in a module that uses a library named `specs`.
fn check_beside(specs: &str, text: &str) -> Result<Vec<u8>, Error> {
    let mut files = Files::default();
    files.add(
        "Lib.antt",
        &format!("pub from Prim.Native.Nat use ℕ\n{specs}\n"),
        NO_LOCATION,
    );

    let library = path(&["Example", "specs"]);
    let number = Term::global(library.clone(), "ℕ");
    let mut module = Module::default();
    module.use_module(library.clone());
    module.define(
        "it",
        number,
        Term::snippet(text, 4, CLAIM, ""),
        false,
        NO_LOCATION,
    );

    let mut project = Project::default();
    project.add_files(&library, files);
    project.add_module(&path(&["Last"]), module);
    check(project, "beside")
}

#[test]
fn a_used_module_brings_in_nothing_but_its_name() {
    check_beside("pub seven : ℕ\nseven = 7", "specs.seven").unwrap();

    for (specs, text) in [
        ("pub seven : ℕ\nseven = 7", "seven"),
        ("pub 42u8 : ℕ\n42u8 = 7", "42u8"),
        ("infix 5 ◌⊞◌\npub ◌⊞◌ : ℕ → ℕ → ℕ\na ⊞ _ = a", "1 ⊞ 2"),
    ] {
        let error = check_beside(specs, text).unwrap_err();
        assert_eq!(error.location_id(), CLAIM, "{error:?}");
    }

    // A constructor in scope would stop this pattern from binding a variable.
    let constructor = "pub from Prim.Native.Nat use zero as n\npub seven : ℕ\nseven = 7";
    check_beside(
        constructor,
        "elim specs.seven [ specs.ℕ.suc n ↦ n | _ ↦ 0 ]",
    )
    .unwrap();
}

#[test]
fn rejects_a_pattern_that_lacks_its_module() {
    let specs = "
pub data Side : Type 0 where
  up : Side
  flip : Side → Side

pattern abbrev pub upright : Side
upright = up";
    let matching = |name: &str| format!("elim specs.up [ specs.flip {name} ↦ 1 | _ ↦ 2 ]");

    for name in ["up", "upright"] {
        check_beside(specs, &matching(&format!("specs.{name}"))).unwrap();

        // The second check finds the module in the cache.
        for _ in 0..2 {
            let error = check_beside(specs, &matching(name)).unwrap_err();
            assert!(error.message().contains("binds a variable"), "{error:?}");
        }
    }
}

const ODD_NAMES: [&str; 7] = ["n+1", "n-1", "1u8", "-1", "'a'", "Color::Red", "x∷[]"];

/// Each would match anything, or hide what a reader takes it for.
#[test]
fn rejects_a_new_variable_that_reads_as_something_else() {
    let specs = "
pub data Side : Type 0 where
  Up : Side
  down : ℕ → Side

pub start : Side
start = down 3

pub two : ℕ × ℕ
two = (1 , 2)

pub Limit : ℕ
Limit = 3

pub count : {S : Type 1} → S → ℕ
count _ = 1";
    let matching = |name: &str| format!("elim specs.start [ specs.down {name} ↦ 1 | _ ↦ 2 ]");
    let refuse = |text: &str, words: &str| {
        let error = check_beside(specs, text).map(drop).expect_err(text);
        assert!(error.message().contains("new variable"), "{text}: {error:?}");
        assert!(error.message().contains(words), "{text}: {error:?}");
    };

    for name in ODD_NAMES {
        refuse(&matching(name), "needs spaces around it");
        refuse(&format!("let {name} : specs.ℕ = 3 in 1"), "needs spaces around it");
        refuse(&format!("specs.count (({name} : specs.ℕ) → specs.ℕ)"), "needs spaces around it");
    }

    refuse(&matching("Limit"), "its module's name");
    refuse(&matching("Other"), "a small letter");
    refuse("let Up = specs.start in 1", "a small letter");
    refuse("let (Limit , n) = specs.two in n", "a small letter");

    refuse(&matching("dwon"), "nothing uses: `dwon`");
    refuse("let n : specs.ℕ = 1 in 1", "nothing uses: `n`");
    refuse("let n : specs.ℕ = 1 in let n : specs.ℕ = n in n", "hide what is called `n`");
    refuse(&format!("let n : specs.ℕ = 1 in (λ (_ : specs.ℕ). n) ({})", matching("n")), "`x ≡ n`");
    refuse("let n : specs.ℕ = 1 in (λ (n : specs.ℕ). n) n", "hide what is called `n`");
    refuse("let n : specs.ℕ = 1 in (λ (_ : specs.ℕ). n) (specs.count ((n : specs.ℕ) → specs.ℕ))", "hide what is called `n`");
    refuse("let specs : specs.ℕ = 1 in specs", "hide what is called `specs`");
    refuse("specs.count ((specs : specs.ℕ) → Unit {0})", "hide what is called `specs`");

    for text in [
        "elim specs.start [ specs.Up ↦ 1 | specs.down n₀' ↦ n₀' ]",
        "let (first , _) = specs.two in first",
        "let a-b_2 : specs.ℕ = 1 in a-b_2",
        "let ◌⊞◌ : specs.ℕ → specs.ℕ → specs.ℕ = λ a _. a in ◌⊞◌ 1 2",
        "(λ (S : Type 0) (f : S → specs.ℕ) (s : S). f s) specs.ℕ (λ a. a) 2",
        "specs.count ((n : specs.ℕ) (N : specs.ℕ) → specs.ℕ)",
    ] {
        check_beside(specs, text).unwrap();
    }
}

/// The names of the λ that a snippet begins with are a function's parameters or a struct's fields.
#[test]
fn a_snippets_own_parameters_may_have_any_plain_name() {
    let given = |text: &str| Term::snippet(text, 4, CLAIM, "");
    let check_function = |body: Term| {
        let library = path(&["Example", "specs"]);
        let mut files = Files::default();
        files.add("Lib.antt", "pub from Prim.Native.Nat use ℕ", NO_LOCATION);
        let number = || Term::global(library.clone(), "ℕ");

        let mut module = Module::default();
        module.use_module(library.clone());
        let ty = Term::pi("n", number(), Term::pi("m", number(), number()));
        module.define("it", ty, body, false, NO_LOCATION);
        let mut project = Project::default();
        project.add_files(&library, files);
        project.add_module(&path(&["Last"]), module);
        check(project, "parameters")
    };

    check_function(given("λ specs N. N")).unwrap();
    check_function(Term::lambda("n", given("λ n. n"))).unwrap();
    for text in ["λ n. λ specs. specs", "λ n m. let specs = n in specs"] {
        let error = check_function(given(text)).map(drop).expect_err(text);
        assert!(error.message().contains("hide what is called"), "{error:?}");
    }
}

#[test]
fn rejects_an_odd_name_in_specs() {
    for name in ODD_NAMES {
        for text in [
            format!("pub same : Type 0 → Type 0\nsame {name} = Unit {{0}}"),
            format!("pub same : ({name} : Type 0) → Type 1\nsame _ = Type 0"),
        ] {
            for library in ["specs", "crate.impls"] {
                let error = check_passing_on(library, &text).map(drop).expect_err(&text);
                assert!(error.message().contains("needs spaces around it"), "{error:?}");
                assert_eq!(error.location_id(), PROOF_FILE, "{error:?}");
            }
            check_passing_on("proofs", &text).unwrap();
        }
    }
    let plain = "infix 50 ◌⊞◌\npub ◌⊞◌ : {A : Type 0} → A → A → A\nN' ⊞ _ = N'";
    check_passing_on("specs", plain).unwrap();
}

#[test]
fn a_tactic_may_choose_a_value_in_the_folder_lemmas_alone() {
    let check_in = |folder: &str, module: &str, text: &str| {
        let mut files = Files::default();
        files.add("Lib.antt", &format!("pub mod {module}"), NO_LOCATION);
        files.add(&format!("{module}.antt"), "pub mod Use", NO_LOCATION);
        files.add(&format!("{folder}/Use.antt"), text, PROOF_FILE);

        let mut project = Project::default();
        project.add_files(&path(&["Rattle", "host", "specs"]), files);
        check(project, "tactic")
    };
    let chosen = "pub same : Type 0 → Type 0\nsame A = search";
    check_in("../lemmas", "Lemmas", chosen).unwrap();
    for folder in ["Lemmas", "lemmas"] {
        check_in(folder, folder, "pub same : Type 0 → Type 0\nsame A = A").unwrap();
        let error = check_in(folder, folder, chosen).unwrap_err();
        assert!(error.message().contains("chooses a value that others read"), "{error:?}");
        assert_eq!(error.location_id(), PROOF_FILE, "{error:?}");
    }
    let wrong = check_in("../lemmas", "Lemmas", "one : Type 0\none = Type 0").unwrap_err();
    assert_eq!(wrong.location_id(), PROOF_FILE);
}

#[test]
fn a_tactic_may_choose_no_value_in_specs_with_its_impls() {
    let check_in = |library: &str, text: &str| {
        let mut files = Files::default();
        files.add("Lib.antt", "pub mod Below", NO_LOCATION);
        files.add("Below.antt", text, PROOF_FILE);

        let mut project = Project::default();
        project.add_files(&path(&Vec::from_iter(library.split('.'))), files);
        check(project, "members")
    };
    let chosen = "pub same : Type 0 → Type 0\nsame A = search";
    for library in [
        "Rattle.host.specs",
        "Rattle.host.specs.ForTests",
        "Rattle.host.crate.impls",
        "Rattle.host.crate.impls.ForTests",
    ] {
        check_in(library, "pub same : Type 0 → Type 0\nsame A = A").unwrap();
        let error = check_in(library, chosen).map(drop).expect_err(library);
        assert!(error.message().contains("chooses a value that others read"), "{error:?}");
        assert_eq!(error.location_id(), PROOF_FILE, "{error:?}");
    }
    // The last is the `proofs/` of a crate that is called `specs`.
    for library in ["host.crate.impl_proofs", "host.crate.proofs", "specs.crate.proofs"] {
        check_in(&format!("Rattle.{library}"), chosen).unwrap();
    }
}

#[test]
fn rejects_a_name_with_two_meanings_in_one_definition_of_specs() {
    let given = |name: &str| {
        format!("pub one : Type 1\none = Type 0\n\npub f : ({name} : Type 0) → Type 1\nf _ = one")
    };
    check_passing_on("specs", &given("other")).unwrap();
    check_passing_on("proofs", &given("one")).unwrap();
    for library in ["specs", "crate.impls"] {
        let error = check_passing_on(library, &given("one")).map(drop).expect_err(library);
        assert!(error.message().contains("`one` means an item here, but line 4"), "{error:?}");
        assert_eq!(error.location_id(), PROOF_FILE, "{error:?}");
    }
}

#[test]
fn rejects_a_member_and_a_modules_name_behind_one_name() {
    for library in ["specs", "proofs"] {
        let check_beside_a_pair = |lines: &str| {
            let mut files = Files::default();
            files.add("Lib.antt", "pub mod Pair\npub mod Use", NO_LOCATION);
            let pair = "pub record Pair : Type 1 where\n  pub f : Type 0\n\npub f : Type 1\nf = Type 0";
            files.add("Pair.antt", pair, NO_LOCATION);
            files.add("Use.antt", &lines.replace("LIBRARY", library), PROOF_FILE);

            let mut project = Project::default();
            project.add_files(&path(&["Host", library]), files);
            check(project, "pair")
        };
        let ty = "from Host.LIBRARY.Pair use Pair";
        let used = "it : Pair → Type 0\nit p = p.f";
        check_beside_a_pair(&format!("{ty}\nuse Host.LIBRARY.Pair as Module\n\n{used}")).unwrap();
        let both = format!("{ty}\nuse Host.LIBRARY.Pair\n\n{used}");
        let error = check_beside_a_pair(&both).unwrap_err();
        assert!(error.message().contains("means the member of `Pair`"), "{error:?}");
        assert_eq!(error.location_id(), PROOF_FILE, "{error:?}");
    }
}

#[test]
fn a_name_may_have_two_meanings_in_the_folder_lemmas_alone() {
    let pair = "pub record Pair : Type 1 where\n  pub f : Type 0\n\npub f : Type 1\nf = Type 0";
    let check_in = |folder: &str, module: &str, text: &str| {
        let mut files = Files::default();
        files.add("Lib.antt", &format!("pub mod {module}"), NO_LOCATION);
        files.add(&format!("{module}.antt"), "pub mod Pair\npub mod Use", NO_LOCATION);
        files.add(&format!("{folder}/Pair.antt"), pair, NO_LOCATION);
        files.add(&format!("{folder}/Use.antt"), &text.replace("MODULE", module), PROOF_FILE);

        let mut project = Project::default();
        project.add_files(&path(&["Rattle", "host", "specs"]), files);
        check(project, "folder")
    };
    let bound = "pub one : Type 1\none = Type 0\n\npub f : (one : Type 0) → Type 1\nf _ = one";
    let of_pair = "Rattle.host.specs.MODULE.Pair";
    let paired = format!("from {of_pair} use Pair\nuse {of_pair}\n\nit : Pair → Type 0\nit p = p.f");
    for text in [bound, paired.as_str()] {
        check_in("../lemmas", "Lemmas", text).unwrap();
        for folder in ["Lemmas", "lemmas"] {
            let error = check_in(folder, folder, text).unwrap_err();
            assert!(error.message().contains(" means "), "{error:?}");
            assert_eq!(error.location_id(), PROOF_FILE, "{error:?}");
        }
    }
    let wrong = check_in("../lemmas", "Lemmas", "one : Type 0\none = Type 0").unwrap_err();
    assert_eq!(wrong.location_id(), PROOF_FILE);
}

#[test]
fn rejects_a_macros_variable_in_a_pattern() {
    let specs = "pub data Two : Type 0 where\n  both : Unit {0} → Unit {0} → Two";
    let matching = |names: &str| {
        let text = format!("let $it = tt in elim (specs.both $it tt) [ specs.both {names} ↦ 1 ]");
        check_beside(specs, &text)
    };

    matching("_a _b").unwrap();
    for names in ["$it _", "$it «|»"] {
        let error = matching(names).unwrap_err();
        assert!(error.message().contains("match anything"), "{error:?}");
    }
}

#[test]
fn rejects_such_a_pattern_in_text_that_never_names_the_module() {
    let mut text = "pub data Side : Type 0 where\n  up : Side\n  flip : Side → Side\n".to_string();
    text += "pattern abbrev pub upright : Side\nupright = up\n";
    text.extend((0..1000).map(|it| format!("pub item{it} : Type 1\nitem{it} = Type 0\n")));

    let (specs, mut files) = (path(&["Host", "specs"]), Files::default());
    files.add("Lib.antt", &text, NO_LOCATION);
    let (names, mut opened) = (path(&["Host", "names"]), Files::default());
    opened.add("Lib.antt", "pub from Host.specs use flip", NO_LOCATION);

    let snippet = |text| Term::snippet(text, 0, CLAIM, "");
    let side = Term::global(specs.clone(), "Side");
    let ty = Term::pi("side", side, snippet("Type 1"));
    let body = snippet("elim side [ flip upright ↦ Type 0 | _ ↦ Type 0 ]");
    let mut module = Module::default();
    module.open(names.clone());
    module.use_module(specs.clone());
    module.define("claim", ty, Term::lambda("side", body), false, CLAIM);

    let mut project = Project::default();
    project.add_files(&specs, files);
    project.add_files(&names, opened);
    project.add_module(&path(&["Host", "claims"]), module);
    let error = check(project, "claims").unwrap_err();
    assert!(error.message().contains("binds a variable"), "{error:?}");
}

/// Checks a file beside a generated type, which has a constructor of two fields and one of none.
/// Another generated module uses the library `specs`.
fn check_passing_on(library: &str, line: &str) -> Result<Vec<u8>, Error> {
    let passes_on = library == "specs";
    let types = path(&["Host", "types"]);
    let shape = || Term::global(types.clone(), "Shape");
    let mut constructors = Fields::default();
    constructors.push("dot", shape());
    constructors.push("both", Term::pi("a", shape(), Term::pi("b", shape(), shape())));

    let mut module = Module::default();
    let ty = Term::snippet("Type 0", 0, NO_LOCATION, "");
    module.define("Shape", ty, Term::Data(constructors), false, NO_LOCATION);

    let mut files = Files::default();
    files.add("Lib.antt", "pub mod Inner", NO_LOCATION);
    files.add("Inner.antt", line, PROOF_FILE);

    let mut project = Project::default();
    project.add_module(&types, module);
    let names = ["Rattle", "host"].into_iter().chain(library.split('.'));
    let library = path(&Vec::from_iter(names));
    project.add_files(&library, files);
    if passes_on {
        let mut user = Module::default();
        user.use_module(library);
        project.add_module(&path(&["Host", "contracts"]), user);
    }
    check(project, "passing")
}

#[test]
fn rejects_a_constructor_that_is_passed_on_under_another_name() {
    for line in [
        "pub from Host.types use both, dot as point",
        "from Host.types use both as pair",
    ] {
        check_passing_on("specs", line).unwrap();
    }
    check_passing_on("proofs", "pub from Host.types use both as pair").unwrap();

    for line in [
        "pub from Host.types use both as pair",
        "pub from Host.types use «both» as pair",
        "pub from Host.types.Shape use both as pair",
    ] {
        let error = check_passing_on("specs", line).unwrap_err();
        assert!(error.message().contains("declared name"), "{error:?}");
        assert_eq!(error.location_id(), PROOF_FILE, "{error:?}");
    }
}

#[test]
fn rejects_a_module_that_is_written_in_place() {
    check_passing_on("specs", "mod Inner where\nfrom Host.types use dot").unwrap();
    check_passing_on("specs", "mod _ (it : Type 0) where\n  own : Type 0\n  own = it").unwrap();

    for library in ["specs", "proofs"] {
        for lines in [
            "pub mod Below where\n  pub from Host.types use both as pair",
            "mod Below where pub from Host.types use both as pair",
            "pub mod Below (it : do Type 0) where\n  pub from Host.types use both as pair",
            "mod Below (it : Type 0) where\n  own : Type 0\n  own = it",
            "pub   mod   Below\n\n  where\n    pub from Host.types use both as pair",
            "mod Below\n-- why\n  where\n    pub from Host.types use both as pair",
            "mod -- why\n  Below where\n    pub from Host.types use both as pair",
            "-- The model's module.\nmod Below -- why\n  where\n    from Host.types use dot",
        ] {
            let error = check_passing_on(library, lines).unwrap_err();
            assert!(error.message().contains("a file of its own"), "{error:?}");
            assert_eq!(error.location_id(), PROOF_FILE, "{error:?}");
        }
    }
}

#[test]
fn rejects_a_module_that_hides_a_library() {
    let mut files = Files::default();
    files.add("Lib.antt", "pub mod Host", NO_LOCATION);
    files.add("Host.antt", "", PROOF_FILE);

    let mut project = Project::default();
    project.add_files(&path(&["Host", "specs"]), files);
    let error = check(project, "hiding").unwrap_err();
    assert!(error.message().contains("begins a library's path"), "{error:?}");
    assert_eq!(error.location_id(), PROOF_FILE, "{error:?}");
}

#[test]
fn rejects_such_a_pattern_at_a_type_that_is_slow_to_compute() {
    let specs = "
from Prim.Native.Nat use suc, zero, ℕ

pub data Side : Type 0 where
  up : Side
  down : Side

abbrev pub Slow : ℕ → Type 0
Slow zero = Side
Slow (suc n) = Slow n

pub data Holder : Type 0 where
  empty : Holder
  holding : Slow 20000 → Holder";
    let binding = |name: &str| format!("elim specs.empty [ specs.holding {name} ↦ 1 | _ ↦ 2 ]");

    let error = check_beside(specs, &binding("up")).map(drop).unwrap_err();
    assert!(error.message().contains("binds a variable"), "{error:?}");
    check_beside(specs, &binding("_")).unwrap();
}

#[test]
fn rejects_two_files_for_one_module() {
    let mut files = Files::default();
    files.add("A.antt", "", 0);
    files.add("A/Lib.antt", "", 1);

    let mut project = Project::default();
    project.add_files(&path(&["First"]), files);

    let error = check(project, "first").unwrap_err();
    assert_eq!(error.message(), "two files define `First.A`");
}

#[test]
fn rejects_a_damaged_interface() {
    let [claims, others] = ["n ≤ n + 1", "n ≤ n + 2"].map(|it| state(it).unwrap());
    let [theorem, other] = [&claims, &others].map(|it| prove("First", it, BY_OMEGA).unwrap());
    let without_records = |bytes: Vec<u8>| bytes[antt_facade::records_length(&bytes)..].to_vec();
    let [theorem, other] = [theorem, other].map(without_records);
    let length = theorem.len();
    let floors_end = theorem.iter().position(|&byte| byte == 0).unwrap();

    // Each replaces some of the theorem's bytes, at either end, in the floors, or in antt's parts.
    for (range, bytes) in [
        (0..1, &[theorem[0] ^ 1][..]),
        (floors_end..floors_end, b"1 0 claim Host claims\n"),
        (length / 2..length / 2 + 1, &[theorem[length / 2] ^ 1]),
        (floors_end..length - 32, &other[floors_end..length - 32]),
        (length - 32..length, &other[length - 32..]),
        (length - 1..length, &[]),
    ] {
        let mut damaged = theorem.clone();
        damaged.splice(range, bytes.iter().copied());

        let error = restate(&claims, &damaged).unwrap_err();
        assert_eq!(error.message(), "an interface is damaged");
    }
}

#[test]
fn lists_a_files_public_functions() {
    let names = antt_facade::public_functions(
        "mod M {𝓁} where
-- pub commented : Unit
abbrev pub first : Unit
first = tt

private : Unit
private = tt

mod _ (x : Unit) where
  pub f-label : Unit
  f-label = x
",
    );

    let found = Vec::from_iter((0..names.count()).map(|index| names.get(index)));
    assert_eq!(found, ["first", "f-label"]);
}

#[test]
fn a_public_block_makes_nothing_in_it_public() {
    let names = antt_facade::public_functions(
        "pub mod Inner where
  private : Unit
  private = tt

  pub shown : Unit
  shown = tt
",
    );

    let found = Vec::from_iter((0..names.count()).map(|index| names.get(index)));
    assert_eq!(found, ["shown"]);
}

#[test]
fn lists_the_names_that_antt_has_in_every_file() {
    let names = strings(antt_facade::built_in_names());

    for own in ["Dec", "yes", "refl", "Unit", "J'", "Path", "Equiv", "V", "cc", "search"] {
        assert!(names.iter().any(|it| it == own), "{own}");
    }
    // A private function and a parameter.
    for other in ["coerced", "A", "Type"] {
        assert!(!names.iter().any(|it| it == other), "{other}");
    }
}

#[test]
fn lists_the_fields_that_a_function_gives() {
    let names = antt_facade::given_fields(
        "abbrev pub f : (g : _) → f-given g
f g = let it = tt in record {
  loop-i = λ _. record { inner = it };
  -- loop-i-measure = λ _. 0;
  loop-j = it;
}
",
    );

    let found = Vec::from_iter((0..names.count()).map(|index| names.get(index)));
    assert_eq!(found, ["f.loop-i", "f.loop-j"]);
}

#[test]
fn lists_the_paths_that_a_file_names() {
    let names = antt_facade::named_paths(
        "mod M {𝓁} where
-- use a.Commented
use a.Whole as Renamed
from a.«in» {𝓁} use x
from package.a use First.x, Second.y

first : Unit
first = package.a.Third.z
",
    );

    let mut found = Vec::from_iter((0..names.count()).map(|index| names.get(index)));
    found.sort();
    let expected = ["a.First", "a.Second", "a.Third.z", "a.Whole", "a.in"];
    assert_eq!(found, expected);
}

#[test]
fn splits_a_product_under_a_lambda() {
    let text = "λ run. (total (a × b) run)\n    -- c × d\n    × (e × f)";
    let product = antt_facade::Product::new(text);

    let factor = |index| {
        (
            product.head(index),
            &text[product.start(index)..product.end(index)],
        )
    };
    let factors = Vec::from_iter((0..product.count()).map(factor));
    assert_eq!(factors, [("total", "(total (a × b) run)"), ("", "(e × f)")]);
    assert_eq!(product.variable(), "run");

    let with_more = antt_facade::Product::new("λ run. a where a = b");
    assert_eq!(with_more.count(), 0);
}

#[test]
fn finds_a_binder_out_of_place() {
    let is_misplaced = |text| antt_facade::binds_elsewhere(text, "x", 1);

    assert!(!is_misplaced("f (λ _ x y. x) λ (a x : ℕ). x -- λ x. x"));
    assert!(is_misplaced("f (λ _ x y. x) λ _ y x. x"));
    assert!(is_misplaced("λ «x». x"));
    assert!(is_misplaced("f\n× g λ (x : ℕ). x"));
}

/// Only a condition's own λ has positions, and a condition is an argument of the spec's own term.
#[test]
fn only_a_condition_has_positions() {
    let is_misplaced = |text| antt_facade::binds_elsewhere(text, "x", 1);

    for text in [
        "λ run. total (λ _ x. x) (λ _ (x : ℕ). x) run λ _ x r. r",
        "λ run. total (λ _. λ x. x) run",
        "λ run. total (λ _. let a = b in λ x. x) run",
        "λ run. (total (λ _ x. x) run) × (g ((λ _ x. x)))",
        "λ run. (n : ℕ) → a → total (λ _ x. x) run",
        "λ run. a × (n : ℕ) × total (λ _ x. x) run",
        "λ run. let a = b in total (λ _ x. x) run",
        "λ run. (total (λ _ x. x) ⊙ (λ _ x. x)) run",
        "λ run. h (total (λ _ x. x) run)",
        // Before an arrow, and in the cases of an `elim`.
        "λ run. total (λ _ x. x) run → total (λ _ x. x) run",
        "λ run. (total (λ _ x. x) run → a) → a",
        "λ run. a × (total (λ _ x. x) run × a → a)",
        "λ run. (h : total (λ _ x. x) run) → a",
        "λ run. {h : total (λ _ x. x) run} (n : b) → a",
        "λ run. a × (h : total (λ _ x. x) run) × b",
        "λ run. elim a [ c ↦ total (λ _ x. x) run | _ ↦ b → total (λ _ x. x) run ]",
        "λ run. total (λ _ x. x) run × elim a [ c ↦ let b = d in total (λ _ x. x) run ]",
    ] {
        assert!(!is_misplaced(text), "{text}");
    }
    for text in [
        // Inside a condition.
        "λ run. total run (λ _ _ r. (λ (a x : ℕ). r ≡ x) 5 3)",
        "λ run. total run (λ _ _ r. f λ a x. r ≡ x)",
        "λ run. total run (λ _ _ r. let is : ℕ → ℕ → Type 0 = λ _ x. r ≡ x in is 5 3)",
        "λ run. total run (λ _ _ r. a × g (λ _ x. x))",
        // Applied at once.
        "λ run. (λ (a x : ℕ). total run (λ _ _ r. r ≡ x)) 5 3",
        "λ run. total run × (λ a x. x) 5 3",
        "λ run. total ((λ a x. x) 5 3) run",
        // The value of a `let`.
        "λ run. let is : ℕ → ℕ → Type 0 = λ _ x. x ≡ 3 in total run (λ _ _ r. is 5 r)",
        // Before an arrow, if it isn't a condition's own.
        "λ run. total (λ x _. x) run → a",
        "λ run. (λ (a x : ℕ). total run) 5 3 → a",
        "λ run. (let x = b in total (λ _ x. x) run) → a",
        "λ run. ((x : ℕ) → total run) → a",
        "λ run. (let is = λ _ x. x in total run) → a",
        "λ run. total run (λ _ _. f λ _ x. x) → a",
        // The same with a name for it, or if that takes the parameter's.
        "λ run. (h : total (λ x _. x) run) → a",
        "λ run. (h : (λ (a x : ℕ). total run) 5 3) → a",
        "λ run. (h : λ _ x. x) → a",
        "λ run. (x : total (λ _ x. x) run) → a",
        "λ run. (h : total (λ x _. x) run) × a",
        "λ run. (x : total (λ _ x. x) run) × a",
        // A condition's own arrow and cases hold no triple.
        "λ run. total run (λ _ _. f (λ _ x. x) → a)",
        "λ run. total run (λ _ _. (h : f (λ _ x. x)) → a)",
        "λ run. total run (λ _ _. (h : f (λ _ x. x)) × a)",
        "λ run. total run (λ _ _. elim a [ c ↦ f (λ _ x. x) ])",
        // In a case of an `elim`, or by its pattern.
        "λ run. elim a [ c ↦ total (λ x _. x) run ]",
        "λ run. elim a [ Some x ↦ total (λ _ x. x) run ]",
        "λ run. elim a [ c ↦ let x = b in total (λ _ x. x) run ]",
        "λ run. elim a [ c ↦ let (b , x) = d in total run ]",
        "λ run. elim a [ c ↦ (λ (a x : ℕ). total run) 5 3 ]",
        // The motive and the cases of an `elim`, if they are a λ themselves.
        "λ run. elim a as (λ _ x. b) [ c ↦ d ]",
        "λ run. elim a [ c ↦ λ _ x. b ]",
        "λ run. total (elim a [ c ↦ λ _ x. b ]) run",
        "λ run. total run (λ _. elim a [ c ↦ λ x. b ])",
        // What the outer λ gives is no condition.
        "λ run x. total run",
        "λ run. λ a x. total run",
    ] {
        assert!(is_misplaced(text), "{text}");
    }

    let is_misplaced = |text| antt_facade::model_binds_elsewhere(text, "x", 0);
    assert!(!is_misplaced("λ x _. x"));
    assert!(is_misplaced("λ _ b. (λ (x : ℕ). x) 3"));
    assert!(is_misplaced("λ _ b. f λ x. x"));
    assert!(is_misplaced("f λ x _. x"));
}

#[test]
fn finds_a_binder_that_is_no_lambda() {
    let is_misplaced = |text| antt_facade::binds_elsewhere(text, "x", 1);

    for text in [
        "λ a. let x = a in x",
        "λ a. let x : ℕ = a in x",
        "λ a. let (b, x) = a in x",
        "λ a. let record { b = x } = a in x",
        "λ a. elim a [ Some x ↦ x | _ ↦ a ]",
        "λ a. elim a [ Some (Some {b = x}) ↦ x | _ ↦ a ]",
        "λ (a, x). x",
        "λ ((a, x) : A). x",
        "λ record { a = x }. x",
        "λ {x}. x",
        "λ {a = x}. x",
        "λ a. (x : ℕ) → x ≡ a",
        "λ a. {x : ℕ} → x ≡ a",
        "λ a. (b x : ℕ) × (x ≡ a)",
        "λ a. do\n  x ← a\n  f x",
        "λ a. do\n  let x = a\n  f x",
        "λ a. record { x : ℕ; low : x ≡ a }",
        "λ a. record { x : ℕ × ℕ; low : a ≡ x.0 }",
        "λ a. record { x : A; low : a ≡ x.now }",
        "λ a. record { b as x : ℕ; low : x ≡ a }",
    ] {
        assert!(is_misplaced(text), "{text}");
    }
    for text in [
        "λ a. let b = x in b",
        "λ a. let b : x = a in b",
        "λ a. elim a [ Some {x = b} ↦ b | _ ↦ x ]",
        "λ (a, b). x",
        "λ record { x = a }. a",
        "λ {x = a}. a",
        "λ a. (b : x) → b ≡ x",
        "λ a. (b : x) × (b ≡ x)",
        "λ a. do\n  b ← x\n  f b",
        "λ a. record { x : ℕ; low : a ≡ 3 }",
        "λ a. record { x : ℕ; low : a.x ≡ xs.0 }",
        "λ a. record { x as b : ℕ; low : b ≡ a }",
        "λ a. record { x = a; low = 3 }",
    ] {
        assert!(!is_misplaced(text), "{text}");
    }
}

#[test]
fn counts_on_through_a_lambda_that_another_gives() {
    let is_misplaced = |text| antt_facade::model_binds_elsewhere(text, "x", 2);

    for text in [
        "λ a b x. x",
        "λ a b. λ x. x",
        "λ a. λ b. λ x y. x",
        "λ a. ((λ (b x : ℕ). x))",
        "λ a {b}. λ x. x",
        "λ a. let c = b in λ b x. x",
    ] {
        assert!(!is_misplaced(text), "{text}");
    }
    for text in [
        "λ a. λ x. x",
        "λ a b. λ c x. x",
        "λ a. (λ b c x. x)",
        "λ a. let c = b in λ b c x. x",
        // These have no position, since they are only a part of what the outer one gives.
        "λ a. elim a [ c ↦ λ b x. x ]",
        "λ a b. f λ x. x",
        "λ a b. (λ x. x) b",
        "λ a b. let c = λ x. x in c",
    ] {
        assert!(is_misplaced(text), "{text}");
    }
}

fn strings(names: antt_facade::Names) -> Vec<String> {
    Vec::from_iter((0..names.count()).map(|index| names.get(index).trim().to_string()))
}

#[test]
fn lists_the_binders_of_one_lambda() {
    let binders = |text| strings(antt_facade::binders(text));

    assert_eq!(
        binders("(λ _ (x _ : ℕ) «data». λ y. x)"),
        ["_", "x", "_", "data"]
    );
    assert_eq!(binders("λ (a, b) {c}. a"), ["", ""]);
    assert!(binders("(λ x. x) y").is_empty());
}

#[test]
fn finds_the_item_that_a_list_brings() {
    let called_b = |list| strings(antt_facade::whole_paths(&format!("from M use {list}"), "b"));

    assert_eq!(called_b("c, -- first\n «a» as\n b"), ["M.a"]);
    assert_eq!(called_b("«b»"), ["M.b"]);
    assert!(called_b("a {- c, b, d -}, b as e").is_empty());
}

#[test]
fn lists_an_argument_at_each_use() {
    let second = |text| strings(antt_facade::arguments(text, "m.f", 1));

    assert_eq!(
        second("m.f a (g b) × m.«f» _ «c» -- m.f d e"),
        ["(g b)", "c"]
    );
    assert_eq!(second("elim x [ m.f a _ ↦ a ]"), ["_"]);
    assert_eq!(second("m.f a λ x. x"), ["λ x. x"]);
    assert_eq!(second("m.f {0} a b"), ["b"]);
    assert_eq!(second("(m.f a) b"), [""]);
    assert_eq!(second("outer.m.f a b × mm.f c d"), ["b"]);
}

#[test]
fn an_application_ends_at_an_operator() {
    let second = |text| strings(antt_facade::arguments(text, "m.f", 1));

    assert_eq!(second("m.f a × m.f b c"), ["", "c"]);
    assert_eq!(second("m.f × g"), [""]);
    assert_eq!(second("m.f a (b × c)"), ["(b × c)"]);
    assert_eq!(second("m.f a + m.f b c"), ["", "c"]);
    assert_eq!(second("m.f + g"), [""]);
    assert_eq!(second("m.f a ∙ b"), [""]);
    assert_eq!(second("m.f a ⊤"), ["⊤"]);

    // Only the scope could tell that this one is an operator.
    assert_eq!(second("m.f a and b"), ["and"]);
}

#[test]
fn an_argument_has_its_projections() {
    let second = |text| strings(antt_facade::arguments(text, "f", 1));

    assert_eq!(second("f (p).0 y"), ["y"]);
    assert_eq!(second("f x (g w).edges.entered l"), ["(g w).edges.entered"]);

    // It keeps its column.
    assert_eq!(antt_facade::arguments("f (p).0", "f", 0).get(0), "   (p).0");
}

#[test]
fn lists_each_name_that_ends_in_a_part() {
    let first = |text| strings(antt_facade::arguments(text, ".f", 0));

    assert_eq!(first("f a × m.«f» b × m.gf c"), ["f", "", "a", "m.f", "", "b"]);
    assert_eq!(first("λ f. a"), ["f", "", ""]);
    assert_eq!(first("(f a"), ["f", "", ""]);
}

#[test]
fn finds_each_name_that_starts_with_a_part() {
    let has = |text| !strings(antt_facade::arguments(text, "f.", 0)).is_empty();

    for text in ["g f", "f.0", "f-a", "«f».a", "g (f .a)", "λ f. a", "(g a"] {
        assert!(has(text), "{text}");
    }
    assert!(!has("m.f × fg.a × g-f -- f"));
}

#[test]
fn the_name_that_a_term_is_read_by_is_no_use() {
    let first = |text, head| strings(antt_facade::arguments(text, head, 0));

    assert!(first("split a b", "it").is_empty());
    assert!(first("with a b", ".it").is_empty());
    assert!(first("f a b", "it.").is_empty());

    assert_eq!(first("it a b", "it"), ["a"]);
    assert_eq!(first("m.it a b", ".it"), ["m.it", "", "a"]);
    assert_eq!(first("λ it. a", ".it"), ["it", "", ""]);
}

#[test]
fn marks_a_use_that_ends_a_pattern() {
    let mark = |text| strings(antt_facade::arguments(text, ".f", 0)).swap_remove(1);

    assert_eq!(mark("elim x [ f a ↦ b ]"), "↦");
    assert_eq!(mark("elim x [ g ((f a)) ↦ b ]"), "↦");
    assert_eq!(mark("elim x [ (f a, c) ↦ b ]"), "↦");
    assert_eq!(mark("elim x [ ((f a)) c ↦ b ]"), "");
    assert_eq!(mark("elim x [ a ↦ f b ]"), "");
    assert_eq!(mark("elim (f x) [ a ↦ b ]"), "");
    assert_eq!(mark("elim x [ f a ∷ c ↦ b ]"), "");
}

#[test]
fn lists_the_dotted_names_before_an_argument() {
    let before = |text| strings(antt_facade::dotted_names_before(text, ".f", 0));

    assert_eq!(before("m.g a ≡ n.h m.f b × m.f c"), ["m.g n.h", "m.g n.h m.f"]);
    assert_eq!(before("m.f m.g a"), [""]);
    assert_eq!(before("m.g (n.h) (m.f b)"), [""]);
    assert_eq!(before("m.g λ a. m.f b"), [""]);
    assert_eq!(before("m.g f"), [""]);
}

#[test]
fn lists_each_part_of_the_operators_that_a_text_names() {
    let parts = |text| strings(antt_facade::operator_parts(text));

    assert_eq!(parts("from M use a, ◌by◌to◌, ◌⊕◌ -- ◌of◌"), ["by", "to", "⊕"]);
    assert_eq!(parts("from M use ◌at◌ as ◌on◌"), ["on"]);
    assert_eq!(parts("let run◌end = a in run b end"), ["end", "run"]);
    assert!(parts("λ run. run").is_empty());
}

#[test]
fn an_interface_has_just_the_items_that_are_passed_on() {
    let interface = |other: &str| {
        let mut passing = Module::default();
        passing.pass_on(path(&["Bottom"]), "Kept");

        let mut project = Project::default();
        let text =
            format!("pub Kept : Type 0\nKept = Unit\n\npub {other} : Type 0\n{other} = Unit");
        let mut files = Files::default();
        files.add("Lib.antt", &text, NO_LOCATION);
        project.add_files(&path(&["Bottom"]), files);
        project.add_module(&path(&["Middle"]), passing);
        project.export(&path(&["Middle"]));
        check(project, &format!("passing-{other}")).unwrap()
    };
    assert_eq!(interface("Left"), interface("Renamed"));

    let cite = |item| {
        let mut top = Module::default();
        top.define(
            "It",
            Term::Universe(0),
            Term::global(path(&["Bottom"]), item),
            false,
            NO_LOCATION,
        );

        let mut project = Project::default();
        project.add_interface(&interface("Left"));
        project.redirect(path(&["Bottom"]), path(&["Middle"]));
        project.add_module(&path(&["Top"]), top);
        check(project, &format!("citing-{item}"))
    };
    cite("Kept").unwrap();
    cite("Left").unwrap_err();
}

#[test]
fn splits_a_product_at_any_indent() {
    for line_start in ["\n", "\n    "] {
        let text = "\nλ run. first run\n× second\n  run\n".replace('\n', line_start);
        let product = antt_facade::Product::new(&text);

        let factor = |index| &text[product.start(index)..product.end(index)];
        assert_eq!(product.count(), 2);
        assert_eq!(factor(0), "first run");
        assert_eq!(factor(1), format!("second{line_start}  run"));
    }
}

#[test]
fn checks_every_file_of_a_whole_folder() {
    let files = [
        ("Lib.antt", "pub mod Sub"),
        ("Sub/Lib.antt", "pub mod Leaf"),
        ("Sub/Leaf.antt", ""),
    ];

    // The last round has no hole.
    for broken in 0..=files.len() {
        let step = format!("whole-{broken}");
        let folder =
            std::env::temp_dir().join(format!("antt-facade-{}-{step}", std::process::id()));
        std::fs::create_dir_all(folder.join("Sub")).unwrap();

        for (index, (file, header)) in files.iter().enumerate() {
            let value = if index == broken { "?" } else { "tt" };
            std::fs::write(
                folder.join(file),
                format!("{header}\nit : Unit {{0}}\nit = {value}\n"),
            )
            .unwrap();
        }

        let mut project = Project::default();
        project.add_folder("Whole", folder.to_str().unwrap());
        project.check_whole("Whole");

        let outcome = check(project, &step);
        assert_eq!(
            outcome.is_ok(),
            broken == files.len(),
            "{broken}: {outcome:?}"
        );
    }
}

#[test]
fn refuses_a_library_that_is_given_twice() {
    let project = |below: &[u8]| {
        let (mut project, mut files) = (Project::default(), Files::default());
        if !below.is_empty() {
            project.add_interface(below);
        }
        files.add("Lib.antt", "pub it : Unit {0}\nit = tt\n", NO_LOCATION);
        project.add_files(&path(&["Twice"]), files);
        project.export(&path(&["Twice"]));
        project
    };
    let interface = check(project(&[]), "once").unwrap();
    let error = check(project(&interface), "twice").unwrap_err();
    assert!(error.message().contains("and given by an interface"), "{error:?}");
}

/// A module with a snippet, in which `v` is a record, below one that cites it and defines a number.
fn below_a_number(text: &str, number: u128) -> Project {
    let specs = "
pub from Prim.Native.Nat use ℕ

pub data Side : Type 0 where
  up : Side
  flip : Side → Side

pub record R : Type 0 where
  pub x : ℕ

pub r : R
r = record { x = 1 }
";
    let mut files = Files::default();
    files.add("Lib.antt", specs, NO_LOCATION);
    let library = path(&["Example", "specs"]);
    let cite = |item| Term::global(library.clone(), item);

    let (mut lower, mut upper) = (Module::default(), Module::default());
    lower.use_module(library.clone());
    let body = Term::let_in("v", cite("r"), Term::snippet(text, 4, CLAIM, ""));
    lower.define("it", cite("ℕ"), body, false, NO_LOCATION);
    let same = Term::global(path(&["Low"]), "it");
    upper.define("same", cite("ℕ"), same, false, NO_LOCATION);
    upper.define("other", cite("ℕ"), Term::Number(number), false, NO_LOCATION);

    let mut project = Project::default();
    project.add_files(&library, files);
    project.add_module(&path(&["Low"]), lower);
    project.add_module(&path(&["High"]), upper);
    project
}

#[test]
fn a_kept_cache_repeats_a_refusal_below_an_edit() {
    let text = "elim specs.up [ specs.flip up ↦ 1 | _ ↦ 2 ]";
    let first = check(below_a_number(text, 0), "below").unwrap_err();
    assert!(first.message().contains("binds a variable"), "{first:?}");
    for number in [0, 1, 1, 2] {
        assert_eq!(check(below_a_number(text, number), "below").unwrap_err(), first);
    }
}

#[test]
fn a_kept_cache_sees_each_edit_of_a_snippet() {
    for text in ["?", "v", "v.y", "Type 0"] {
        check(below_a_number("v.x", 0), "edits").unwrap();
        check(below_a_number(text, 0), "edits").unwrap_err();
        check(below_a_number(text, 1), "edits").unwrap_err();
    }
}

#[test]
fn refuses_a_cache_that_saw_a_fault() {
    let cache = std::env::temp_dir().join(format!("antt-facade-fault-{}", std::process::id()));
    let is_accepted = || {
        let mut project = Project::default();
        project.add_module(&path(&["Own"]), Module::default());
        antt_facade::check(project, cache.to_str().unwrap(), 1).is_accepted()
    };

    assert!(is_accepted());
    std::fs::write(cache.join("fault"), []).unwrap();
    assert!(!is_accepted());
}
