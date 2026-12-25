// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A name, or a sequence of operators, that could be read in two ways is refused, and the longer spelling that says which is meant is not.

use super::modules::run_as;
use super::nm;
use crate::elab::error::ElabError;
use crate::session::{CheckOptions, MemoryModules, Status};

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

const FILES: [(&str, &str); 2] = [
    ("t.Base", BASE),
    (
        "t.Rec",
        "from t.Base use N, z\n\npub record Rec : Type 0 where\n  pub f : N\n  pub ◌*◌ : N → N → N\n\n\
         infixl 6 ◌*◌\npub ◌*◌ : N → N → N\nx * y = z\n\ninfixl 6 ◌+◌\npub ◌+◌ : N → N → N\nx + y = z\n",
    ),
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
