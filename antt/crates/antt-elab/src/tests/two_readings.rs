// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A name, or a sequence of operators, that could be read in two ways is refused, and the longer spelling that says which is meant is not.

use super::modules::run_as;
use super::nm;
use crate::elab::error::ElabError;
use crate::session::{CheckOptions, MemoryModules, Status, check_with};

const BASE: &str = "\
pub data N : Type 0 where
  z : N
  s : N → N

infixl 6 ◌∘◌
pub ◌∘◌ : N → N → N
x ∘ y = x

infixl 6 ◌∘◌∘◌
pub ◌∘◌∘◌ : N → N → N → N
◌∘◌∘◌ x y w = w
";

const FILES: [(&str, &str); 12] = [
    ("t.Base", BASE),
    (
        "t.App",
        "from t.Base use N\nmod App (a : N) where\n\npub v : N\nv = a\n",
    ),
    (
        "t.Rec",
        "from t.Base use N, z\n\npub record Rec : Type 0 where\n  pub f : N\n  pub ◌*◌ : N → N → N\n\n\
         infixl 6 ◌*◌\npub ◌*◌ : N → N → N\nx * y = z\n\ninfixl 6 ◌+◌\npub ◌+◌ : N → N → N\nx + y = z\n",
    ),
    ("t.Low", "pub data t : Type 0 where\n  zz : t\n"),
    ("t.Use.Low", "pub data t : Type 0 where\n  zz : t\n"),
    ("t.Alt", "pub mod App\n"),
    (
        "t.Alt.App",
        "from package.t.Base use N, z\nmod App (a : N) where\n\npub v : N\nv = z\n",
    ),
    ("t.Use.Pass", "pub use package.t.Alt as t\n"),
    ("t.Two", "pub data D : Type 0 where\n  a : D\n  b : D\n"),
    ("t.Third", "pub data D : Type 0 where\n  a : D\n"),
    ("t.Swap", "pub from t.Two use D, a as b, b as a\n"),
    ("t.Other", "pub data Other : Type 0 where\n  o : Other\n"),
];

/// The first error of the module `t.Use` of the text `header` and `body`, with its code.
fn first_error(header: &str, body: &str) -> Option<(String, ElabError)> {
    let text = format!("from t.Base use N, z, s{header}\n\n{body}");
    let c = run_as(&FILES, "t.Use", &text);
    let mut all = c
        .stopped
        .into_iter()
        .chain(c.decls.into_iter().flat_map(|d| {
            assert!(
                d.status == Status::Admitted || !d.errors.is_empty(),
                "{}",
                d.name
            );
            d.errors
        }));
    let e = all.next()?;
    let code = e.message.matter().map_or("", |it| it.code());
    Some((code.to_string(), e))
}

/// Asserts that the text is refused with `code`, in words that name each of `both`.
#[track_caller]
fn refused(header: &str, body: &str, code: &str, both: &[&str]) {
    let (found, e) = first_error(header, body).expect("it is refused");
    let said = e.words().into_owned();
    assert_eq!(found, code, "{said}");
    for name in both {
        assert!(said.contains(name), "{name}: {said}");
    }
}

#[track_caller]
fn accepted(header: &str, body: &str) {
    if let Some((_, e)) = first_error(header, body) {
        panic!("{}", e.words());
    }
}

const TWO: &str = "read-by-two-operators";

/// A `where` block, a record and the lines of a block tell of the operators that they declare or bring below a text.
#[test]
fn an_operator_further_down_in_a_block_is_a_reading_too() {
    let both = ["`◌∘◌`", "`◌∘◌∘◌`"];
    let three = "infixl 6 ◌∘◌∘◌\n    ◌∘◌∘◌ : N → N → N → N\n    ◌∘◌∘◌ x y w = w\n";
    let record = "record R : Type 0 where\n  pub ◌∘◌∘◌ : N → N → N → N\n\n";
    let texts = [
        |go: &str, three: &str| {
            format!(
                "p : N → N → N → N\np a b c = go\n  where\n    go : N\n    go = {go}\n    {three}"
            )
        },
        |go: &str, _: &str| {
            format!(
                "p : R → N → N → N → N\np r a b c = go\n  where\n    go : N\n    go = {go}\n    open r use ◌∘◌∘◌\n"
            )
        },
        |go: &str, _: &str| {
            format!(
                "record S (a b c : N) : Type 0 where\n  pub law : Is ({go})\n  pub ◌∘◌∘◌ : N → N → N → N\n"
            )
        },
        |go: &str, _: &str| {
            format!("mod _ (a b c : N) where\n  p : N\n  p = {go}\n\n  from t.Base use ◌∘◌∘◌\n")
        },
    ];
    for text in texts {
        let text = |go: &str| format!("{record}Is : N → Type 0\nIs _ = N\n\n{}", text(go, three));
        refused(", ◌∘◌", &text("a ∘ b ∘ c"), TWO, &both);
        accepted(", ◌∘◌", &text("(a ∘ b) ∘ c"));
    }
}

/// The operator further down has its fixity in a block, so nothing is known of its levels above.
#[test]
fn a_message_names_the_operator_that_reads_the_text() {
    let below = "mod _ where\n  infixl 6 ◌∘◌∘◌\n  ◌∘◌∘◌ : N → N → N → N\n  ◌∘◌∘◌ x y w = w\n";
    let text = format!("p : N → N → N → N\np a b c = a ∘ b ∘ c\n\n{below}");
    refused(", ◌∘◌", &text, TWO, &["`◌∘◌`", "`◌∘◌∘◌`"]);
}

/// `◌∘◌` twice and `◌∘◌∘◌` once read the same words.
#[test]
fn two_operators_in_scope_read_one_sequence() {
    let p = "p : N → N → N → N\np a b c = ";
    let both = ["`◌∘◌`", "`◌∘◌∘◌`"];
    refused(", ◌∘◌, ◌∘◌∘◌", &format!("{p}a ∘ b ∘ c\n"), TWO, &both);
    accepted(", ◌∘◌, ◌∘◌∘◌", &format!("{p}(a ∘ b) ∘ c\n"));
    accepted(", ◌∘◌, ◌∘◌∘◌", &format!("{p}◌∘◌∘◌ a b c\n"));
    accepted(", ◌∘◌", &format!("{p}a ∘ b ∘ c\n"));
}

/// By their levels `!` has a right operand here, and a reader may take it for a postfix sign.
#[test]
fn a_fixity_does_not_choose_between_two_operators() {
    let text = |body: &str| {
        format!(
            "infixl 6 ◌! ◌!◌\n◌! : N → N\n◌! a = a\n\n◌!◌ : N → N → N\n◌!◌ a b = b\n\n\
             infixl 5 ◌-◌\n◌-◌ : N → N → N\n◌-◌ a b = a\n\ninfix 9 -◌\n-◌ : N → N\n-◌ a = a\n\n\
             p : N\np = {body}\n"
        )
    };
    refused("", &text("z ! - z"), TWO, &["`-◌`", "`◌-◌`"]);
    accepted("", &text("z ! (- z)"));
    accepted("", &text("(z !) - z"));
}

/// Levels clash in the longer operator's place, so the shorter one takes its words.
#[test]
fn an_operator_that_only_its_levels_keep_out() {
    let text = |body: &str| {
        let mut all = String::from("infixr 2 ~◌\ninfixl 1 ◌!\ninfixl 6 ◌⊕◌\ninfixr 6 ◌⊗◌\n");
        for name in ["⟨◌⟩", "~◌", "~◌!", "◌!"] {
            all.push_str(&format!("\n{name} : N → N\n{name} a = a\n"));
        }
        for name in ["⟨◌⊕◌⟩", "◌⊕◌", "◌⊗◌"] {
            all.push_str(&format!("\n{name} : N → N → N\n{name} a b = a\n"));
        }
        format!("{all}\np : N → N\np a = {body}\n")
    };
    let both = ["`~◌`", "`~◌!`", "levels clash"];
    refused("", &text("⟨ ~ a ⊕ a ⊗ a ! ⟩"), TWO, &both);
    accepted("", &text("⟨ (~ a) ⊕ a ⊗ a ! ⟩"));
}

/// The other operator is declared further down, or is being declared.
#[test]
fn an_operator_that_cannot_be_used_yet_is_a_reading_too() {
    let below = "infixl 6 ◌∘◌∘◌\n◌∘◌∘◌ : N → N → N → N\n◌∘◌∘◌ x y w = ";
    let p = |body: &str| format!("p : N → N → N → N\np a b c = {body}\n\n{below}w\n");
    let both = ["`◌∘◌`", "`◌∘◌∘◌`", "declared or brought further down"];
    refused(", ◌∘◌", &p("a ∘ b ∘ c"), TWO, &both);
    accepted(", ◌∘◌", &p("(a ∘ b) ∘ c"));
    let own = |body: &str| format!("{below}go\n  where\n    go : N\n    go = {body}\n");
    refused(", ◌∘◌", &own("x ∘ y ∘ w"), TWO, &both[..2]);
    accepted(", ◌∘◌", &own("(x ∘ y) ∘ w"));
}

/// The words are read as names, and an operator declared further down has one of them as its part.
#[test]
fn names_that_an_operator_further_down_could_read() {
    let text = |body: &str| {
        format!(
            "plus : N\nplus = z\n\np : (N → N → N → N) → N\np f = {body}\n\n\
             infixl 6 ◌plus◌\n◌plus◌ : N → N → N\nx plus y = x\n"
        )
    };
    refused("", &text("f z plus z"), TWO, &["`◌plus◌`"]);
    accepted("", &text("f z (plus) z"));
}

/// In a face, `∧` is the prelude's, and the file declares `◌∧◌` further down.
#[test]
fn a_sign_of_a_face_is_a_part_of_an_operator_further_down() {
    let text = |sign: &str, own: &str| {
        format!(
            "p : (i j : 𝕀) → N [ i = 0 {sign} j = 0 ↦ z ]\np i j = z\n\n\
             infixl 6 ◌{own}◌\n◌{own}◌ : N → N → N\nx {own} y = x\n"
        )
    };
    refused("", &text("∧", "∧"), "no-connective", &["`∧`"]);
    accepted("", &text("Prim.Cof.∧", "∧"));
    accepted("", &text("∧", "⊓"));
}

/// A part of an operator is a name that the prelude brings.
#[test]
fn a_part_of_an_operator_is_a_name_of_the_prelude() {
    let text = |body: &str| {
        format!("infixl 6 ◌yes◌\n◌yes◌ : N → N → N\n◌yes◌ x y = x\n\np : N\np = {body}\n")
    };
    let code = "name-part-is-a-name-too";
    refused("", &text("z yes z"), code, &["`yes`", "`◌yes◌`"]);
    accepted("", &text("◌yes◌ z z"));
}

/// A name means an item in one clause and a variable in another. Only a host asks for a warning of that.
#[test]
fn a_name_is_an_item_and_is_bound_elsewhere_in_the_declaration() {
    let warnings = |body: &str, asked: bool| {
        let text = format!("from t.Base use N, z, s\n\nn : N\nn = z\n\n{body}");
        let files = FILES.map(|(name, text)| (name.to_string(), text.to_string()));
        antt_terms::with_large_stack(move |stack| {
            let options = CheckOptions {
                read_by_others: asked.then_some(|module| module == "t.Use"),
                ..CheckOptions::on(stack)
            };
            let mut files = MemoryModules(files.into_iter().collect());
            let c = check_with(&text, "t.Use", &mut files, options);
            assert!(c.accepted(), "{text}");
            let all = c.decls.into_iter().flat_map(|d| d.noted);
            let all = all.filter(|note| note.kind.is_a_warning());
            Vec::from_iter(all.map(|note| (note.at.text(&text).to_string(), note.spelled().1)))
        })
    };
    let two = "f : (n : N) → N\nf z = n\nf (s m) = m\n";
    let found = warnings(two, true);
    let [(at, said)] = &found[..] else {
        panic!("{found:?}");
    };
    assert_eq!(at, "n");
    assert!(
        said.starts_with(crate::report::BOUND_ELSEWHERE_NOTE) && said.contains("line 6 binds"),
        "{said}"
    );
    assert!(warnings(two, false).is_empty());
    for (bound, lines) in [
        (
            "a `where` function",
            "f : N → N\nf z = n\nf (s m) = n\n  where\n    n : N\n    n = m\n",
        ),
        (
            "an opened field",
            "record R : Type 0 where\n  pub n : N\n\nf : R → N → N\nf r z = n\nf r (s m) = n\n  where\n    open r use n\n",
        ),
    ] {
        let found = warnings(lines, true);
        assert!(
            matches!(&found[..], [(at, _)] if at == "n"),
            "{bound}: {found:?}"
        );
    }
    for one in [
        "f : (k : N) → N\nf z = n\nf (s m) = m\n",
        "f : N → N\nf z = n\nf (s m) = k\n  where\n    k : N\n    k = m\n",
        "record R : Type 0 where\n  pub n : N\n\nf : R → N → N\nf r z = r.n\nf r (s m) = n\n",
        "record R : Type 0 where\n  pub n : N\n\nf : R → N → N\nf r z = n\nf r (s m) = k\n  where\n    open r use n as k\n",
        // (a variable that hides an item everywhere has one meaning)
        "f : (n : N) → N\nf n = n\n",
        // (another declaration is another matter)
        "f : N → N\nf m = n\n\ng : (n : N) → N\ng m = m\n",
    ] {
        assert!(warnings(one, true).is_empty(), "{one}");
    }
}

/// `*` of an `open` line brings a field whose name the file declares further down.
#[test]
fn a_name_that_a_star_brings_is_declared_further_down() {
    let text = |name: &str| {
        format!(
            "record R : Type 0 where\n  c : N\n\nrecord Q : Type 0 where\n  r : R\n  open r use *\n  \
             law : Id N c z\n\n{name} : N\n{name} = z\n"
        )
    };
    refused("", &text("c"), "not-in-scope", &["`c`", "further down"]);
    accepted("", &text("d"));
}

/// A line below the header brings a name that a parameter of the file has.
#[test]
fn a_line_brings_the_name_of_a_parameter_of_the_file() {
    let text = |line: &str| {
        format!(
            "from t.Base use N, z\nmod Use (v : N) where\nfrom t.App z use {line}\n\np : N\np = v\n"
        )
    };
    let run = |line| run_as(&FILES, "t.Use", &text(line));
    let c = run("v");
    let e = (c.stopped.iter())
        .chain(c.decls.iter().flat_map(|d| d.errors.iter()))
        .next();
    let e = e.expect("it is refused");
    let code = e.message.matter().map(|it| it.code());
    assert_eq!(code, Some("name-of-a-use-is-bound-here"), "{}", e.words());
    let c = run("v as w");
    assert!(c.stopped.is_none() && c.decls.iter().all(|d| d.errors.is_empty()));
    // (a line that applies nothing is read before the parameter is bound)
    let code = |header: &str| {
        let c = run_as(&FILES, "t.Use", &format!("{header}\np : N\np = z\n"));
        let e = (c.stopped.iter()).chain(c.decls.iter().flat_map(|d| d.errors.iter()));
        let code = e
            .map(|e| e.message.matter().map(|it| it.code().to_string()))
            .next();
        code.flatten()
    };
    let line = "from t.Base use N, z";
    let refused = Some("name-of-a-use-is-bound-here".to_string());
    let head = |name: &str| format!("mod Use ({name} : N) where\n");
    assert_eq!(code(&format!("{}{line}, s as n\n", head("n"))), refused);
    assert_eq!(code(&format!("{line}, s as n\n{}", head("n"))), refused);
    assert_eq!(code(&format!("{}{line}, s as n\n", head("m"))), None);
}

/// `t.Swap` passes each of two constructors on under the name of the other.
#[test]
fn a_line_through_a_type_brings_the_constructor_that_the_path_means() {
    let found = |lines: &str| {
        let text = format!("{lines}\n\np : D → D\np d = d\n");
        let c = run_as(&FILES, "t.Use", &text);
        let e = (c.stopped.iter()).chain(c.decls.iter().flat_map(|d| d.errors.iter()));
        e.map(|e| e.words().into_owned()).next()
    };
    for (module, is_refused) in [("t.Swap", true), ("t.Two", false)] {
        for lines in [
            format!("from {module} use D, D.a"),
            format!("from {module} use D\nfrom D use a"),
        ] {
            assert_eq!(
                found(&lines).is_some(),
                is_refused,
                "{lines}: {:?}",
                found(&lines)
            );
        }
    }
    // (nor does a line go through a type that a later line of its block brings anew)
    let block = |later: &str| {
        let lines =
            format!("from t.Two use D\n\nmod _ where\n  from D use a\n{later}\n  q : D\n  q = a\n");
        found(&lines)
    };
    assert_eq!(block(""), None);
    assert!(block("  from t.Third use D\n").is_some());
}

/// Two blocks, one in the other, bring two modules under one name.
#[test]
fn a_name_leads_to_two_modules_in_two_blocks() {
    let text = |inner: &str| {
        format!(
            "mod _ (n : N) where\n  use t.App n as X\n\n  a : N\n  a = X.v\n\n  mod _ (m : N) where\n    \
             use t.App m as {inner}\n\n    b : N\n    b = {inner}.v\n"
        )
    };
    refused("", &text("X"), "name-of-a-use-is-bound-here", &["`X`"]);
    accepted("", &text("Y"));
}

/// `*` brings a type or a module of the name `t`, the library's, and a line below the header begins with it.
#[test]
fn a_glob_covers_the_library_of_a_line_below_the_header() {
    let code = |glob: &str, first: &str| {
        let text = format!(
            "from package.t.Base use N, z\n{glob}\nmod _ (n : N) where\n  from {first}.App n use v\n\n  a : N\n  a = v\n"
        );
        let c = run_as(&FILES, "t.Use", &text);
        let mut all = c
            .stopped
            .into_iter()
            .chain(c.decls.into_iter().flat_map(|d| d.errors));
        all.next().map(|e| {
            e.message
                .matter()
                .map_or(e.words().into_owned(), |it| it.code().to_string())
        })
    };
    let glob = "from package.t.Use.Low use *\n";
    let module = "from package.t.Use.Pass use *\n";
    for it in [module, glob] {
        assert_eq!(code(it, "t").as_deref(), Some("glob-covers-a-library"));
    }
    assert_eq!(code(glob, "package.t"), None);
    assert_eq!(code("", "t"), None);
}

/// `Rec` is a type with a member `◌*◌` and a module with another.
#[test]
fn an_operator_behind_a_type_and_a_module() {
    let text = |body: &str| format!("p : N\np = {body}\n");
    let both = "\nuse t.Rec\nfrom t.Rec use Rec";
    let code = "operator-of-a-type-and-of-a-module";
    refused(both, &text("z Rec.* z"), code, &["`Rec`", "`◌*◌`"]);
    accepted(both, &text("z Rec.+ z"));
    accepted("\nuse t.Rec as M\nfrom t.Rec use Rec", &text("z M.* z"));
}

/// `Q` is a type and a module, and a front end lends an item behind the type, as `Q.◌+◌`, which the module has too.
#[test]
fn an_operator_of_a_module_and_one_that_a_host_lends_behind_a_type() {
    use crate::session::entry::{Entry, GuestScope, ImportLine, Lent::Global};
    use crate::{names::NameTable, span::Span};
    let low = "pub data N : Type 0 where\n  z : N\n\npub data Q : Type 0 where\n\ninfixl 6 ◌+◌ ◌*◌\npub ◌+◌ : N → N → N\nm + n = m\n\npub ◌*◌ : N → N → N\nm * n = n\n";
    let mut resolve = MemoryModules([("L".to_string(), low.to_string())].into_iter().collect());
    let lines = [ImportLine::new("L", Span::default())];
    let options = CheckOptions::on(antt_terms::StackBudget::UNLIMITED);
    let mut entry = Entry::open("Host", &lines, &mut resolve, options).expect("opens");
    let [ty, plus, times] = ["Q", "◌+◌", "◌*◌"].map(|it| entry.named("L", &nm(it))[0].global);
    let src = "z Q.+ z";
    let mut names = NameTable::unbranded(src);
    let mut builder = entry.builder();
    let another = "operator-of-a-type-and-of-a-module";
    for (lent, wanted) in [
        (None, None),
        (Some(plus), None),
        (Some(times), Some(another)),
    ] {
        let lent = lent.map(|it| super::entry::path(Some(Global(ty)), "◌+◌", Global(it), ""));
        let scope = GuestScope {
            uses: super::leaves(&["L.{z, Q}", "L as Q"]),
            paths: Vec::from_iter(lent),
            ..GuestScope::default()
        };
        let at = Span::new(0, src.len());
        let read = entry.term(&mut names, &mut builder.group(&[], &[]), at, &scope);
        let found = (read.err()).map(|e| e.message.matter().map_or("", |it| it.code()));
        assert_eq!(found, wanted);
    }
}
