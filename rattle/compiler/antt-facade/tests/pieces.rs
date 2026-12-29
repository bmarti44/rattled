// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: a description names no piece, and a private module's are set apart.

//! A generated module that is large enough to be divided, as an author's file sees it.

use antt_facade::Error;
use antt_facade::Fields;
use antt_facade::Files;
use antt_facade::Level;
use antt_facade::Levels;
use antt_facade::Module;
use antt_facade::NO_LOCATION;
use antt_facade::Path;
use antt_facade::Project;
use antt_facade::Signature;
use antt_facade::Term;

/// How many numbers a large module defines. Each one's index is its location id.
const COUNT: u32 = 64;
const FILE: u32 = 1000;

fn path(names: &[&str]) -> Path {
    let mut path = Path::default();
    names.iter().for_each(|name| path.push(name));
    path
}

fn own(item: &str) -> Term {
    Term::global(path(&["Own"]), item)
}

fn natural() -> Term {
    Term::global(path(&["Prim", "Native", "Nat"]), "ℕ")
}

/// Has `n7 : N7 = 7` and `N7 = ℕ` and so on, but for each body that `other` gives.
fn large(other: impl Fn(u32) -> Option<Term>) -> Module {
    large_above(0, other)
}

/// The same, with a bound on the level.
fn large_above(least: u32, other: impl Fn(u32) -> Option<Term>) -> Module {
    let mut module = Module::default();
    module.take_level();
    module.set_signature(Signature::above(Level::number(least)));
    for index in 0..COUNT {
        let (name, ty) = (format!("n{index}"), format!("N{index}"));
        let body = other(index).unwrap_or(Term::Number(index.into()));
        module.define(&name, own(&ty), body, false, index);
        module.define(&ty, Term::Universe(0), natural(), false, index);
    }
    module
}

fn project_of(module: Module) -> Project {
    let mut project = Project::default();
    project.add_module(&path(&["Own"]), module);
    project
}

fn with_file(mut project: Project, text: &str) -> Project {
    let mut files = Files::default();
    files.add("Lib.antt", &format!("mod User {{𝓁}} where\n{text}\n"), FILE);
    project.add_files(&path(&["User"]), files);
    project
}

/// A test's checks share a cache.
fn check(project: Project, step: &str) -> Result<Vec<u8>, Error> {
    let cache = std::env::temp_dir().join(format!("antt-facade-{}-{step}", std::process::id()));
    let report = antt_facade::check(project, cache.to_str().unwrap(), 4);
    if report.is_accepted() {
        Ok(report.interface().to_vec())
    } else {
        Err(report.error(0))
    }
}

fn names_a_piece(interface: &[u8]) -> bool {
    let interface = String::from_utf8_lossy(interface);
    ["Own.piece'", "Own-'.piece'"].iter().any(|it| interface.contains(it))
}

#[test]
fn each_item_is_found_in_the_module_itself() {
    let mut generated = Module::default();
    generated.take_level();
    generated.open(path(&["Own"]));
    generated.define("cited", own("N7"), own("n7"), false, 0);
    let named = Term::snippet("n8 {l}", 0, 1, "l");
    generated.define("named", own("N8"), named, false, 1);

    let mut project = project_of(large(|_| None));
    project.add_module(&path(&["Generated"]), generated);
    project.export(&path(&["Generated"]));

    let mut text = "use Own {𝓁} as own\nfrom Prim.Native.Nat use ℕ\n".to_string();
    text += "data Is : ℕ → Type 0 where\n  is : (n : ℕ) → Is n\n";
    for index in 0..COUNT {
        text += &format!("is{index} : Is own.n{index}\nis{index} = is {index}\n");
    }

    let interface = check(with_file(project, &text), "found").unwrap();
    assert!(names_a_piece(&interface));
}

#[test]
fn an_exported_module_stays_whole() {
    let mut project = project_of(large(|_| None));
    project.export(&path(&["Own"]));
    assert!(!names_a_piece(&check(project, "exported").unwrap()));
}

/// Nothing imports the module, and the cache has seen each piece without the mistake. The first 8
/// numbers are spread over all the pieces.
#[test]
fn an_error_or_a_hole_in_any_piece_fails_the_check() {
    check(project_of(large(|_| None)), "mistakes").unwrap();

    for wrong in 0..8 {
        let mistakes: [(&dyn Fn() -> Term, &str); 3] = [
            (&|| Term::Universe(0), "Type"),
            (&|| Term::snippet("?", 0, wrong, ""), "this hole needs"),
            (&|| own("missing"), "`Own` doesn't export `missing`"),
        ];
        for (mistake, expected) in mistakes {
            let module = large(|index| (index == wrong).then(mistake));
            let error = check(project_of(module), "mistakes").unwrap_err();

            assert_eq!(error.location_id(), wrong, "{error:?}");
            assert!(error.message().contains(expected), "{error:?}");
            assert!(!error.message().contains("piece"), "{error:?}");
        }
    }
}

/// The bound 100 and the first piece's 0 have the digits of the bound 1000.
#[test]
fn a_piece_never_takes_the_place_of_another() {
    let with = |wrong: u32| {
        let mut module = large_above(100, |index| (index == wrong).then_some(Term::Universe(0)));
        module.set_signature(Signature::above(Level::number(1000)));
        module.define("higher", natural(), Term::Number(0), false, FILE);
        check(project_of(module), "digits")
    };

    for wrong in 0..8 {
        assert_eq!(with(wrong).unwrap_err().location_id(), wrong);
    }
    with(COUNT).unwrap();
}

#[test]
fn a_module_never_takes_the_place_of_another() {
    for wrong in 0..2 {
        let mut project = Project::default();
        for which in 0..2 {
            let module = large(|_| (which == wrong).then_some(Term::Universe(0)));
            project.add_module(&path(&["Own"]), module);
        }
        check(project, "namesakes").unwrap_err();
    }
}

#[test]
fn a_name_is_defined_only_once() {
    let mut module = large(|_| None);
    module.define("n9", own("N1"), own("n1"), false, 0);
    check(project_of(module), "twice").unwrap_err();
}

#[test]
fn constructors_may_share_a_name() {
    let mut module = large(|_| None);
    for name in ["A", "B", "C"] {
        let mut constructors = Fields::default();
        constructors.push("only", own(name));
        module.define(name, Term::Universe(0), Term::Data(constructors), false, 0);
    }

    let text = "from Own {𝓁} use A, C, only\na : A\na = only\nc : C\nc = only";
    check(with_file(project_of(module), text), "shared").unwrap();
}

#[test]
fn an_author_neither_sees_nor_names_a_piece() {
    let refusal = |text| check(with_file(project_of(large(|_| None)), text), "author").unwrap_err();

    let error = refusal("from Own {𝓁} use n3\nwrong : Type 0\nwrong = n3");
    assert!(error.message().contains("N3"), "{error:?}");
    assert!(!error.message().contains("piece"), "{error:?}");

    for text in [
        "from Own.piece'0 use N0",
        "from Own-'.piece'0 use N0",
        "from package.Own-'.piece'0 use N0",
        "use Own-' as own",
    ] {
        assert_eq!(refusal(text).location_id(), FILE, "{text}");
    }
}

/// `Generated` cites two numbers and may have an author's text. Returns what antt's own file for it says.
fn over_large(large: Module, text: Option<&str>, step: &str) -> Result<String, Error> {
    let mut generated = Module::default();
    generated.take_level();
    generated.use_module(path(&["Own"]));
    generated.define("first", natural(), own("n7"), false, FILE);
    generated.define("second", own("N8"), own("n8"), false, FILE + 1);
    if let Some(text) = text {
        generated.define("written", natural(), Term::snippet(text, 0, FILE + 2, "l"), false, FILE + 2);
    }
    let mut project = project_of(large);
    project.add_module(&path(&["Generated"]), generated);
    check(project, step)?;
    let cache = std::env::temp_dir().join(format!("antt-facade-{}-{step}", std::process::id()));
    let file = std::fs::read(cache.join("Generated.oantt")).unwrap();
    Ok(String::from_utf8_lossy(&file).into_owned())
}

/// The number of the module's pieces that antt's own file for another one names.
fn pieces_named(file: &str) -> usize {
    let after = file.split("Own-'.piece'").skip(1);
    let numbers = after.map(|it| it.split(|it: char| !it.is_ascii_digit()).next().unwrap());
    std::collections::BTreeSet::from_iter(numbers).len()
}

#[test]
fn only_the_pieces_that_have_what_a_module_cites_are_imported() {
    let file = over_large(large(|_| None), None, "direct").unwrap();
    assert!((1..=4).contains(&pieces_named(&file)), "{}", pieces_named(&file));
}

#[test]
fn verdicts_keep_the_name_that_the_kernels_read() {
    let mut program = Module::default();
    program.take_level();
    // As in large(), twice COUNT definitions suffice for a division.
    for index in 0..2 * COUNT {
        program.define(&format!("n{index}"), natural(), Term::Number(index.into()), false, index);
    }
    program.define("theorem", natural(), Term::Number(1), false, NO_LOCATION);
    let mut project = Project::default();
    project.add_module(&path(&["Program"]), program);
    check(project, "verdict").unwrap();
    let cache = std::env::temp_dir().join(format!("antt-facade-{}-verdict", std::process::id()));
    let file = std::fs::read(cache.join("Program.oantt")).unwrap();
    let names = String::from_utf8_lossy(&file);
    assert!(names.split("Program.piece'").skip(1).any(|name| {
        let end = name.trim_start_matches(|c: char| c.is_ascii_digit());
        end.len() < name.len() && end.starts_with(".theorem")
    }));
    assert!(!names.contains("Program-'.piece'"));
}

/// Even a generated module without a snippet imports the whole module when it is exported.
#[test]
fn an_exported_module_imports_no_private_piece() {
    for opaque in [false, true] {
        let mut generated = Module::default();
        generated.take_level();
        generated.define("first", natural(), own("n7"), opaque, NO_LOCATION);
        let mut project = project_of(large(|_| None));
        if opaque {
            // Own can be set apart. Generated is exported and must still import it whole.
            project.hold_back(&path(&["Own"]), &Path::default());
        }
        project.add_module(&path(&["Generated"]), generated);
        project.export(&path(&["Generated"]));
        let step = format!("whole-import-{opaque}");
        check(project, &step).unwrap();

        let cache = std::env::temp_dir().join(format!("antt-facade-{}-{step}", std::process::id()));
        assert_eq!(cache.join("Own-'.oantt").is_file(), opaque);
        let file = std::fs::read(cache.join("Generated.oantt")).unwrap();
        let file = String::from_utf8_lossy(&file);
        let imports = file.lines().find(|it| it.starts_with("--@ imports-written ")).unwrap();
        assert_eq!(imports, "--@ imports-written Own");
    }
}

/// Its library may see no piece then.
#[test]
fn an_author_names_no_piece_in_a_generated_module_either() {
    over_large(large(|_| None), Some("Own.n9 {l}"), "written").unwrap();
    for text in ["Own.piece'0.n9 {l}", "Own-'.piece'0.n9 {l}", "package.Own-'.piece'0.n9 {l}"] {
        let error = over_large(large(|_| None), Some(text), "written").unwrap_err();
        assert_eq!(error.location_id(), FILE + 2, "{text}: {error:?}");
    }
}

/// With more definitions, the module has more pieces, and most definitions get another. The checks share a cache.
#[test]
fn an_item_that_moved_to_another_piece_is_found_and_checked_there() {
    let grown = |ty: Option<Term>| {
        let mut module = Module::default();
        module.take_level();
        for index in 0..512 {
            module.define(&format!("more{index}"), natural(), Term::Number(0), false, index);
        }
        for index in 0..COUNT {
            let is_changed = index == 7 && ty.is_some();
            let (ty, body) = match &ty {
                Some(ty) if is_changed => (Term::Universe(1), ty.clone()),
                _ => (Term::Universe(0), natural()),
            };
            let number = if is_changed { natural() } else { Term::Number(index.into()) };
            module.define(&format!("N{index}"), ty, body, false, index);
            module.define(&format!("n{index}"), own(&format!("N{index}")), number, false, index);
        }
        module
    };
    fn piece_of_seven(file: &str) -> &str {
        let pieces = file.split("Own-'.piece'").skip(1);
        let mut names = pieces.filter_map(|it| it.split_once('.'));
        names.find_map(|(piece, item)| item.starts_with("n7").then_some(piece)).unwrap()
    }
    let first = over_large(large(|_| None), None, "moved").unwrap();
    let second = over_large(grown(None), None, "moved").unwrap();
    assert_ne!(piece_of_seven(&first), piece_of_seven(&second));
    let error = over_large(grown(Some(Term::Universe(0))), None, "moved").unwrap_err();
    assert_eq!(error.location_id(), FILE, "{error:?}");
    over_large(large(|_| None), None, "moved").unwrap();
}

/// The public body reaches a private item through another module. Both the piece and the item's value
/// change. Each check over the earlier files has to give exactly the interface of a fresh one.
#[test]
fn the_interface_after_a_move_is_the_fresh_one() {
    let make = |more: u32, number: u128| {
        let mut module = large(|it| (it == 7).then_some(Term::Number(number)));
        for it in 0..more {
            module.define(&format!("more{it}"), natural(), Term::Number(0), false, it);
        }
        let mut project = project_of(module);
        let mut middle = Module::default();
        middle.take_level();
        middle.define("first", natural(), own("n7"), false, NO_LOCATION);
        project.add_module(&path(&["Middle"]), middle);
        let mut public = Module::default();
        public.take_level();
        let first = Term::global(path(&["Middle"]), "first");
        public.define("value", natural(), first, false, NO_LOCATION);
        project.add_module(&path(&["Public"]), public);
        project.export(&path(&["Public"]));
        project
    };
    let mut interfaces = Vec::new();
    for (more, number) in [(0, 7), (512, 7), (512, 8), (0, 7)] {
        let fresh = format!("fresh-{}", interfaces.len());
        let earlier = check(make(more, number), "reuse-after-move").unwrap();
        assert!(earlier == check(make(more, number), &fresh).unwrap());
        let names = String::from_utf8_lossy(&earlier);
        assert!(names.contains("Own.piece'"));
        assert!(!names.contains("Own-'.piece'"));
        interfaces.push(earlier);
    }
    assert!(interfaces[1] != interfaces[2]);
    assert!(interfaces[0] == interfaces[3]);
}

/// A process keeps the citation, which names the module, and the next check divides that otherwise.
#[test]
fn a_kept_definition_finds_an_item_that_moved() {
    let mut first = Module::default();
    first.take_level();
    first.define("cites", natural(), own("n7"), false, NO_LOCATION);
    let kept = first.keep_last();
    assert!(!kept.is_empty());

    let over = |more: u32, module: Module| {
        let mut own = large(|_| None);
        (0..more).for_each(|it| own.define(&format!("more{it}"), natural(), Term::Number(0), false, it));
        let mut project = project_of(own);
        project.add_module(&path(&["Generated"]), module);
        check(project, "kept")
    };
    over(0, first).unwrap();
    let mut again = Module::default();
    again.take_level();
    kept.define_in(&mut again, NO_LOCATION);
    over(512, again).unwrap();
}

/// Each of the two has its bound, and so its piece. The module takes neither from there.
#[test]
fn a_name_that_two_pieces_declare_goes_by_its_type() {
    let with = |wrong: bool| {
        let mut module = large(|_| None);
        for (name, least) in [("A", 0), ("C", 1)] {
            let mut constructors = Fields::default();
            constructors.push("only", Term::pi("_", natural(), own(name)));
            module.set_signature(Signature::above(Level::number(least)));
            module.define(name, Term::Universe(0), Term::Data(constructors), false, 0);
        }
        let mut generated = Module::default();
        generated.take_level();
        generated.set_signature(Signature::above(Level::number(1)));
        let made = |item: &str| Term::apply(own("only"), own(item));
        generated.define("a", own("A"), made("n1"), false, FILE);
        generated.define("c", own("C"), made(if wrong { "C" } else { "n1" }), false, FILE + 1);
        let mut project = project_of(module);
        project.add_module(&path(&["Generated"]), generated);
        check(project, "two-homes")
    };
    with(false).unwrap();
    assert_eq!(with(true).unwrap_err().location_id(), FILE + 1);
}

/// A private module of this size has pieces, and an exported one has layers. The last check takes those from its cache.
#[test]
fn a_description_finds_its_piece_and_names_none() {
    let described = |is_exported: bool, item: &str| {
        let mut module = large(|_| None);
        for index in 0..512 {
            let ty = Term::pi("_", own("N9"), Term::Universe(0));
            module.define(&format!("more{index}"), ty, Term::lambda("given", own("N7")), false, index);
        }
        let mut project = project_of(module);
        if is_exported {
            project.export(&path(&["Own"]));
        }
        project.describe(&path(&["Own"]), item);
        let cache = std::env::temp_dir().join(format!("antt-facade-{}-described", std::process::id()));
        antt_facade::check(project, cache.to_str().unwrap(), 4)
    };

    let expected = "\"Own.more7\" {𝓁} : \"Own.N9\" {𝓁} → Type 0\n\"Own.more7\" = λ given. \"Own.N7\" {𝓁}\n\n";
    for is_exported in [false, true, true] {
        assert_eq!(described(is_exported, "more7").described().get(0), expected);
    }
    assert!(described(false, "missing").error(0).message().contains("`missing` isn't there"));
}

#[test]
fn a_bound_on_the_level_reaches_only_what_cites_it() {
    let sort = || Term::UniverseAboveLevel(0);
    let text = |text: &str, id| Term::snippet(text, 0, id, "l");
    let mut lower = Module::default();
    lower.take_level();
    lower.define("Free", sort(), text("Unit {l}", 1), false, 1);
    lower.set_signature(Signature::above(Level::number(1)));
    lower.define("Bound", sort(), text("Type 0 × Unit {l}", 2), false, 2);
    let mut project = project_of(lower);
    project.export(&path(&["Own"]));
    let interface = check(project, "bound").unwrap();
    let has = |name: &str| {
        interface
            .windows(name.len())
            .any(|it| it == name.as_bytes())
    };
    assert!(has("Own.Free") && !has("Own.Bound"));

    let mut upper = Module::default();
    upper.take_level();
    upper.define("AlsoFree", sort(), own("Free"), false, 3);
    upper.define("AlsoBound", sort(), own("Bound"), false, 4);
    let mut project = Project::default();
    project.add_interface(&interface);
    project.add_module(&path(&["Upper"]), upper);
    let file = "from Upper {0} use AlsoBound, AlsoFree\na : Type 0\na = AlsoFree\nb : Type 1\nb = AlsoBound";
    check(with_file(project, file), "above").unwrap();
}

#[test]
fn a_citation_passes_further_levels() {
    let sort = || Term::UniverseAboveLevel(0);
    let above = |key| {
        let mut least = Level::default();
        least.raise_to_further(0, 1);
        let mut signature = Signature::above(least);
        signature.push("m", key, Level::default());
        signature
    };
    let at = |level| {
        let mut levels = Levels::default();
        levels.push(level);
        Term::global_at(path(&["Own"]), "Both", levels)
    };

    let mut module = large(|_| None);
    module.define("Two", sort(), at(Level::number(2)), false, 101);
    module.set_signature(above(7));
    let both = Term::snippet("Type m × Unit {l}", 0, 102, "l");
    module.define("Both", sort(), both, false, 102);
    module.define(
        "Same",
        sort(),
        Term::pi("_", own("N1"), own("Both")),
        false,
        103,
    );

    let file =
        "from Own {0} use Same, Two\na : Type 3\na = Two\nb {m} : Type (m + 1)\nb = Same {m, 0}";
    check(with_file(project_of(module), file), "further").unwrap();
}

/// With `bounded` or `plain` alone, the values are all that their piece or module has.
#[test]
fn a_type_of_values_takes_no_level_wherever_it_ends_up() {
    for others in [
        &[][..],
        &["a", "z"],
        &["bounded"],
        &["plain"],
        &["a", "bounded"],
    ] {
        let mut module = Module::default();
        module.take_level();
        for &name in others {
            let least = Level::number(u32::from(name.len() > 1));
            let (ty, body) = match name {
                "plain" => (natural(), Term::Number(0)),
                _ => (own("Values"), Term::Record(Fields::default())),
            };
            module.set_signature(Signature::above(least));
            module.define(name, ty, body, false, 0);
        }

        let mut signature = Signature::default();
        signature.allow_empty();
        module.set_signature(signature);
        for name in ["Values", "Others"] {
            let record = Term::Declared(Fields::default());
            module.define(name, Term::Universe(0), record, false, 0);
        }

        let mut passing = Module::default();
        passing.take_level();
        passing.define("leveled", natural(), Term::Number(0), false, 0);
        passing.pass_on(path(&["Own"]), "Values");

        let mut project = project_of(module);
        project.export(&path(&["Own"]));
        project.add_module(&path(&["Passing"]), passing);
        let text = "from Passing use Values\nuse Passing {𝓁} as passing\n\
                    same : Values → passing.Values\nsame it = it";
        let outcome = check(with_file(project, text), "values");
        assert!(outcome.is_ok(), "{others:?}: {:?}", outcome.err());
    }
}

#[test]
fn a_function_by_cases_takes_a_level_only_if_its_constructor_may() {
    let only = |term: Term| {
        let mut fields = Fields::default();
        fields.push("End", term);
        fields
    };
    let with = |namesakes: &[&str], file: &str| {
        let mut module = Module::default();
        module.take_level();
        module.define("leveled", natural(), Term::Number(0), false, 0);
        for &name in namesakes {
            let data = Term::Data(only(own(name)));
            module.define(name, Term::Universe(0), data, false, 0);
        }

        let mut signature = Signature::default();
        signature.allow_empty();
        module.set_signature(signature);
        let data = Term::Data(only(own("Chain")));
        module.define("Chain", Term::Universe(0), data, false, 0);
        let ty = Term::pi("_", own("Chain"), own("Chain"));
        let cases = Term::cases(path(&["Own"]), only(own("End")));
        module.define("last", ty, cases, false, 0);
        check(with_file(project_of(module), file), "cases")
    };

    let user = "end : Chain → Chain\nend it = last it";
    let (bare, leveled) = ("from Own use Chain, last", "from Own {𝓁} use Chain, last");
    with(&[], &format!("{bare}\n{user}")).unwrap();
    with(&["Other"], &format!("{bare}\n{user}")).unwrap_err();
    with(&["Other"], &format!("{leveled}\n{user}")).unwrap();
}

/// An opened item would otherwise take the place of a name in the source.
#[test]
fn a_piece_withholds_what_its_module_does() {
    let with = |withheld: &str| {
        let mut module = large(|index| Some(Term::snippet("seven", 0, COUNT + index, "")));
        module.open(path(&["Lower"]));
        module.withhold(COUNT + 9, withheld);

        let mut lower = Module::default();
        lower.define("seven", natural(), Term::Number(7), false, FILE);
        let mut project = Project::default();
        project.add_module(&path(&["Lower"]), lower);
        project.add_module(&path(&["Own"]), module);
        check(project, "withheld")
    };

    with("other").unwrap();
    assert_eq!(with("seven").unwrap_err().location_id(), COUNT + 9);
}

/// With plain numbers, the piece for the bound 1000 would have the name of the first for the bound 100.
#[test]
fn no_piece_takes_the_place_of_another() {
    for wrong in 0..8 {
        let mut module = Module::default();
        module.take_level();
        module.set_signature(Signature::above(Level::number(100)));
        for index in 0..2 * COUNT {
            let body = match index == wrong {
                true => Term::Universe(0),
                false => Term::Number(0),
            };
            module.define(&format!("n{index}"), natural(), body, false, index);
        }
        module.set_signature(Signature::above(Level::number(1000)));
        module.define("last", natural(), Term::Number(0), false, 2 * COUNT);
        check(project_of(module), "clash").unwrap_err();
    }
}

/// `all` cites each `n` and a recursive type, and so joins them. The cache has seen the module without the mistake.
#[test]
fn an_error_among_many_that_belong_together_fails_the_check() {
    let joined = |wrong: Option<u32>| {
        let mut module = large(|index| (Some(index) == wrong).then_some(Term::Universe(0)));
        let cite = |body, index| Term::let_in("it", own(&format!("n{index}")), body);
        let mut constructors = Fields::default();
        constructors.push("next", Term::pi("_", own("Chain"), own("Chain")));
        module.define("Chain", Term::Universe(0), Term::Data(constructors), false, COUNT);
        let last = Term::let_in("it", own("Chain"), Term::Number(0));
        let body = (0..COUNT).fold(last, cite);
        module.define("all", natural(), body, true, COUNT);
        module.define("lemma", natural(), own("all"), true, COUNT);
        with_file(project_of(module), "use Own {𝓁} as own\nit : own.N7\nit = own.n7")
    };
    check(joined(None), "together").unwrap();
    for wrong in 0..4 {
        let error = check(joined(Some(wrong)), "together").unwrap_err();
        assert_eq!(error.location_id(), wrong, "{error:?}");
        assert!(!error.message().contains("piece"), "{error:?}");
    }
}

/// `all` cites each `n`, whose type is its `N`. Either of two namesakes would be right alone.
#[test]
fn a_namesake_among_many_that_belong_together_fails_the_check() {
    let joined = |extra: &str| {
        let mut module = large(|_| None);
        let cite = |body, index| Term::let_in("it", own(&format!("n{index}")), body);
        module.define("all", natural(), (0..COUNT).fold(Term::Number(0), cite), true, COUNT);
        module.define("lemma", natural(), own("all"), true, COUNT);
        module.define(extra, Term::Universe(0), natural(), false, COUNT);
        project_of(module)
    };
    check(joined("Other"), "namesake").unwrap();
    for name in ["N0", "N1", "N2", "N3"] {
        check(joined(name), "namesake").unwrap_err();
    }
}

/// An exported module that is large enough to be divided in layers.
mod layers {
    use antt_facade::Error;
    use antt_facade::Files;
    use antt_facade::Module;
    use antt_facade::Path;
    use antt_facade::Project;
    use antt_facade::Term;

    /// It has twice as many definitions.
    const COUNT: u32 = 1024;
    const OWN: &str = "Crate.Own";

    fn path(name: &str) -> Path {
        let mut path = Path::default();
        name.split('.').for_each(|part| path.push(part));
        path
    }

    fn own(item: &str) -> Term {
        Term::global(path(OWN), item)
    }

    /// Has `value7-it : type7-it = 7` and `type7-it = ℕ` and so on, but for each type that `other` changes or
    /// leaves out. A value's location id is its number.
    fn large(other: impl Fn(u32) -> Option<Option<Term>>) -> Module {
        let mut module = Module::default();
        module.take_level();
        for index in 0..COUNT {
            let (value, ty) = (format!("value{index}-it"), format!("type{index}-it"));
            module.define(&value, own(&ty), Term::Number(index.into()), false, index);

            let natural = || Some(Term::global(path("Prim.Native.Nat"), "ℕ"));
            if let Some(body) = other(index).unwrap_or_else(natural) {
                module.define(&ty, Term::Universe(0), body, false, COUNT + index);
            }
        }
        module.define("spare", Term::Universe(1), Term::Universe(0), false, 0);
        module
    }

    /// A test's checks share a cache.
    fn check(name: &str, module: Module, below: &[u8], test: &str) -> Result<Vec<u8>, Error> {
        let mut project = Project::default();
        if !below.is_empty() {
            project.add_interface(below);
        }
        project.add_module(&path(name), module);
        project.export(&path(name));

        let cache = format!("antt-facade-{}-{test}-{name}", std::process::id());
        let cache = std::env::temp_dir().join(cache);
        let report = antt_facade::check(project, cache.to_str().unwrap(), 4);
        if !report.is_accepted() {
            return Err(report.error(0));
        }
        let interface = report.interface();
        Ok(interface[antt_facade::records_length(interface)..].to_vec())
    }

    /// Of a module that cites one value.
    fn interface_above(below: &[u8], test: &str) -> Vec<u8> {
        let mut upper = Module::default();
        upper.take_level();
        upper.define("cited", own("type7-it"), own("value7-it"), false, 0);
        check("Upper", upper, below, test).unwrap()
    }

    /// Most of the first values are in another piece than their types.
    #[test]
    fn an_edit_reaches_what_cites_it() {
        let interface = check(OWN, large(|_| None), &[], "edit").unwrap();
        assert!(String::from_utf8_lossy(&interface).contains("'.piece'0_0_0_"));

        for edited in 0..2 {
            let unit = || Term::snippet("Unit", 0, COUNT + edited, "");
            let changed = large(|index| (index == edited).then(|| Some(unit())));
            let error = check(OWN, changed, &[], "edit").unwrap_err();
            assert_eq!(error.location_id(), edited, "{error:?}");

            let removed = large(|index| (index == edited).then_some(None));
            let error = check(OWN, removed, &[], "edit").unwrap_err();
            assert_eq!(error.location_id(), edited, "{error:?}");
            assert!(error.message().contains("doesn't export"), "{error:?}");

            check(OWN, large(|_| None), &[], "edit").unwrap();
        }
    }

    #[test]
    fn a_new_definition_renames_no_other() {
        let before = check(OWN, large(|_| None), &[], "new").unwrap();
        let mut larger = large(|_| None);
        larger.define("new", own("type7-it"), own("value7-it"), false, 0);
        let after = check(OWN, larger, &[], "new").unwrap();

        assert!(before != after);
        let above = interface_above(&before, "before");
        assert!(above == interface_above(&after, "after"));
        let stands_in = |name| String::from_utf8_lossy(&above).contains(name);
        assert!(!stands_in("Crate-Own''") && !stands_in("Crate-Own-'-'"));
    }

    /// The item comes from its piece, and an author's file still finds it in the module and nowhere else.
    #[test]
    fn later_checks_find_each_item() {
        let below = check(OWN, large(|_| None), &[], "later").unwrap();
        let mut passing = Module::default();
        passing.pass_on(path(OWN), "value7-it");
        let passed = check("Passing", passing, &below, "later").unwrap();
        assert!(!String::from_utf8_lossy(&passed).contains("value8-it"));

        let mut missing = Module::default();
        missing.define("cited", own("type7-it"), own("absent"), false, 3);
        let error = check("Missing", missing, &below, "later").unwrap_err();
        assert_eq!(error.message(), "`Crate.Own` doesn't export `absent`");

        let mut wrong = Module::default();
        wrong.take_level();
        wrong.define("cited", own("value7-it"), own("value8-it"), false, 4);
        let error = check("Wrong", wrong, &below, "later").unwrap_err();
        assert!(error.message().contains("`Crate.Own.value7-it"), "{error:?}");

        let written = |text: &str| {
            let (mut project, mut files) = (Project::default(), Files::default());
            files.add("Lib.antt", text, 5);
            project.add_interface(&below);
            project.add_files(&path("User"), files);
            project.export(&path("User"));
            let cache = format!("antt-facade-{}-later-User", std::process::id());
            let cache = std::env::temp_dir().join(cache);
            antt_facade::check(project, cache.to_str().unwrap(), 4).is_accepted()
        };
        assert!(written("from Crate.Own use value7-it\n"));
        assert!(written("use Crate.Own as layers\n"));
        assert!(!written("use Crate-Own' as layers\n"));
        assert!(!written("use Crate-Own-' as layers\n"));
    }
}

/// A check with no text mounts only what each library imports.
mod few_mounts {
    use antt_facade::Files;
    use antt_facade::Module;
    use antt_facade::Path;
    use antt_facade::Project;
    use antt_facade::Report;
    use antt_facade::Term;

    const DEEP: &str = "pub data Light : Type 0 where
  red : Light
  green : Light
";
    const NEAR: &str = "from Deep.Below use Light, green, red
pub data Same : Light → Light → Type 0 where
  refl : {it : Light} → Same it it

abbrev pub Claim : Type 0
Claim = Same red green
";

    fn path(name: &str) -> Path {
        let mut path = Path::default();
        name.split('.').for_each(|part| path.push(part));
        path
    }

    fn add_text(project: &mut Project, library: &str, text: &str) {
        let mut files = Files::default();
        files.add("Lib.antt", text, 1);
        project.add_files(&path(library), files);
    }

    fn check(project: Project, step: &str) -> Report {
        let cache = std::env::temp_dir().join(format!("antt-facade-{}-few-{step}", std::process::id()));
        antt_facade::check(project, cache.to_str().unwrap(), 2)
    }

    /// The false claim is about a library that its module doesn't import.
    #[test]
    fn a_refusal_names_what_is_not_imported_as_a_check_with_text_does() {
        let mut below = Project::default();
        for (library, text) in [("Deep.Below", DEEP), ("Near.By", NEAR)] {
            add_text(&mut below, library, text);
            below.export(&path(library));
        }
        let below = check(below, "below");

        let message = |has_text: bool, proof: &'static str| {
            let (mut project, mut own) = (Project::default(), Module::default());
            project.add_interface(below.interface());
            if has_text {
                add_text(&mut project, "Written", "");
            }
            let near = |item| Term::global(path("Near.By"), item);
            own.define("it", near("Claim"), near(proof), true, 2);
            project.add_module(&path("Own"), own);
            project.add_module(&path("Last"), Module::default());
            check(project, "above").error(0).message().to_string()
        };
        for proof in ["refl", "red"] {
            assert_eq!(message(false, proof), message(true, proof));
        }
        assert!(message(false, "refl").contains("Deep.Below.green"));
    }
}
