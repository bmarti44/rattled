// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: a macro's $name in a tuple or record pattern is refused, and an
// application ends at an operator, and an argument has its projections.

//! What a term has at each position of a λ or an application, from antt's parser alone.

use std::collections::BTreeSet;
use std::ops::RangeInclusive;

use antt_elab::cst::Cst;
use antt_elab::cst::Decl;
use antt_elab::cst::Expr;
use antt_elab::cst::ExprId;
use antt_elab::cst::Item;
use antt_elab::cst::LamBinder;
use antt_elab::cst::LetLhs;
use antt_elab::cst::RecField;
use antt_elab::cst::Stmt;
use antt_elab::layout::layout;
use antt_elab::parse::parse;
use antt_elab::token::TokIx;
use antt_elab::token::TokKind;
use antt_elab::token::lex;
use antt_terms::StackBudget;

use crate::application::atoms;
use crate::application::may_be_operator;
use crate::import_line::Brings;
use crate::import_line::HOLE;
use crate::import_line::Line;
use crate::import_line::parts;
use crate::outline::Names;
use crate::product::PREFIX;
use crate::product::as_file;
use crate::product::may_spell;
use crate::stacks::on_large_stack;
use crate::term::Snippet;

/// The binders of a term that is one λ. A pattern or an implicit binder has the empty name, and any
/// other term has no binders.
pub fn binders(text: &str) -> Names {
    let file = as_file(text);
    on_large_stack(move |stack| {
        Names(read_binders(&file, stack).unwrap_or_default())
    })
}

/// For each use of the name `head`, the text of its argument at `index`, which is empty if it has none.
/// `a.m.f` counts as a use of `m.f`, but not of `f`. A term that doesn't parse has no uses.
/// An operator that is a word counts as an argument.
/// The head `.f` stands for each name whose last part is `f`, wherever it is, and a term that doesn't
/// parse has one. A use then gives that name first, then `↦` if it ends a case's pattern or an item of
/// a tuple there. The head `f.` likewise stands for `f` and each name like `f.a` or `f-a`.
pub fn arguments(text: &str, head: &str, index: usize) -> Names {
    // This only saves parsing.
    if outer_part(head).is_none() && !may_spell(text, head) {
        return Names(Vec::new());
    }

    let (file, head) = (as_file(text), head.to_string());
    on_large_stack(move |stack| {
        let unread = || match outer_part(&head) {
            Some(part) => vec![part.to_string(), String::new(), String::new()],
            None => Vec::new(),
        };
        let uses = read_arguments(&file, &head, index, stack);
        let is_part = outer_part(&head).is_some();
        let strings = |it: Use| match is_part {
            true => vec![it.name, it.mark.to_string(), it.argument],
            false => vec![it.argument],
        };
        Names(uses.map_or_else(unread, |all| all.into_iter().flat_map(strings).collect()))
    })
}

/// For each of the uses that `arguments` lists, the dotted names outside of any brackets that stand before
/// that argument in its sequence, but the head, with spaces between them. Behind a module's name each may
/// begin an operator, and a word after it may be a later part of that operator.
pub fn dotted_names_before(text: &str, head: &str, index: usize) -> Names {
    let (file, head) = (as_file(text), head.to_string());
    on_large_stack(move |stack| {
        let uses = read_arguments(&file, &head, index, stack).unwrap_or_default();
        Names(uses.into_iter().map(|it| it.dotted_before.join(" ")).collect())
    })
}

/// The parts of each operator that an import brings, by the name that it gives it, or that a term names, and so
/// of each that the term declares.
pub fn operator_parts(text: &str) -> Names {
    // This only saves reading it.
    if !text.contains(HOLE) {
        return Names(Vec::new());
    }

    let names: Vec<String> = match (Line::read(text).map(|it| it.brings), lex(text)) {
        (Some(Brings::Items(items)), _) => items.into_iter().map(|(_, alias)| alias).collect(),
        (None, Ok(tokens)) => {
            let all = (0..tokens.toks.len() as u32).map(TokIx);
            let names = all.filter(|it| tokens.kind(*it) == TokKind::Name);
            names.map(|it| tokens.text(text, it).to_string()).collect()
        }
        _ => Vec::new(),
    };
    let operators = names.iter().filter(|it| it.contains(HOLE));
    let found: BTreeSet<&str> = operators.flat_map(|it| parts(it)).collect();
    Names(found.into_iter().map(String::from).collect())
}

/// A name with one of its arguments.
struct Use {
    name: String,
    mark: &'static str,
    argument: String,
    dotted_before: Vec<String>,
}

/// The `f` of `.f` or `f.`.
fn outer_part(head: &str) -> Option<&str> {
    head.strip_prefix('.').or(head.strip_suffix('.'))
}

/// Whether one of the term's patterns has a `$name`, which it would then bind afresh: the left side of a
/// case has one, or a tuple's or a record's pattern in a `let`, a λ or a `do` binds one. A binder that is only
/// a name is no pattern. A term that doesn't parse may have one.
pub(crate) fn has_dollar_pattern(snippet: &Snippet, stack: StackBudget) -> bool {
    // This only saves parsing.
    let marks = ["↦", ",", "record"];
    let may_have =
        snippet.text.contains('$') && marks.iter().any(|mark| snippet.text.contains(mark));
    may_have && read_dollar_pattern(snippet, stack).unwrap_or(true)
}

fn read_dollar_pattern(snippet: &Snippet, stack: StackBudget) -> Option<bool> {
    let file = as_file(&(" ".repeat(snippet.column as usize) + &snippet.text));
    let tokens = layout(&file, lex(&file).ok()?).ok()?;
    let tree = parse(&file, &tokens, stack).ok()?;

    let patterns = patterns_in(&tree).into_iter().chain(bound_apart_in(&tree));
    let in_patterns = patterns.flatten();
    let mut words = in_patterns.map(|it| tokens.text(&file, TokIx(it)));
    Some(words.any(|word| word.len() > 1 && word.starts_with('$')))
}

fn read_binders(file: &str, stack: StackBudget) -> Option<Vec<String>> {
    let tokens = layout(file, lex(file).ok()?).ok()?;
    let tree = parse(file, &tokens, stack).ok()?;
    let spelling = |token: &TokIx| tokens.text(file, *token);

    let Decl::Def { body, .. } = tree.decl(*tree.file.first()?) else {
        return None;
    };
    let mut term = tree.expr(*body);
    while let Expr::Seq(items) = term
        && let [Item::Paren { inner, .. } | Item::Tail(inner)] = &items[..]
    {
        term = tree.expr(*inner);
    }

    let Expr::Lam { binders, .. } = term else {
        return None;
    };
    let names = binders.iter().flat_map(|binder| match binder {
        LamBinder::Name(name) | LamBinder::Underscore(name) => vec![spelling(name)],
        LamBinder::Typed(typed) => typed.names.iter().map(spelling).collect(),
        _ => vec![""],
    });
    Some(names.map(String::from).collect())
}

fn read_arguments(file: &str, head: &str, index: usize, stack: StackBudget) -> Option<Vec<Use>> {
    let tokens = layout(file, lex(file).ok()?).ok()?;
    let tree = parse(file, &tokens, stack).ok()?;
    let span = |token: TokIx| Some(tokens.toks.get(token.0 as usize)?.span);

    // Anything but a name keeps its column, so that its lines still line up.
    let text_of = |atom: &[Item]| {
        if let [Item::Name(name) | Item::Underscore(name)] = atom {
            return Some(tokens.text(file, *name).to_string());
        }
        let first = tree.item_toks(atom.first()?).0;
        let last = tree.item_toks(atom.last()?).1;
        let (before, text) = file
            .get(..span(last)?.end as usize)?
            .split_at_checked(span(first)?.start as usize)?;
        let column = before.chars().rev().take_while(|it| *it != '\n').count();
        Some(" ".repeat(column) + text)
    };

    let (part, longer) = (outer_part(head), format!(".{head}"));
    let is_head = |name: &str| match part {
        Some(first) if head.ends_with('.') => name.split(['.', '-']).next() == Some(first),
        Some(last) => name == last || name.ends_with(head),
        None => name == head || head.contains('.') && name.ends_with(&longer),
    };
    // `as_file` calls the term by a name of its own.
    let is_use = |name: TokIx| {
        let is_in_term = span(name).is_some_and(|it| it.start as usize >= PREFIX.len());
        is_in_term && is_head(tokens.text(file, name))
    };

    let patterns = patterns_in(&tree);
    let ends_a_pattern = |first: TokIx, last: TokIx| {
        let around = patterns.iter().find(|it| it.contains(&first.0));
        around.is_some_and(|pattern| {
            let mut after = (last.0 + 1..=*pattern.end()).map(|it| tokens.text(file, TokIx(it)));
            after.find(|it| *it != ")").is_none_or(|it| it == ",")
        })
    };

    let (mut found, mut heads) = (Vec::new(), BTreeSet::new());
    let ends = |it: &Item| matches!(it, Item::Times(_)) || may_be_operator(file, &tokens, it);
    let sequences = tree.exprs().iter().filter_map(|expr| match expr {
        Expr::Seq(items) => Some(items),
        _ => None,
    });
    let applications = sequences.flat_map(|all| all.split(ends).map(move |it| (all, it)));
    for (sequence, application) in applications {
        let Some(end) = application.last().map(|it| tree.item_toks(it).1) else {
            continue;
        };

        // Any of its names counts as a head, since an operator that is a word may stand before it.
        let atoms = Vec::from_iter(atoms(application));
        for (position, atom) in atoms.iter().enumerate() {
            if let [Item::Name(name) | Item::QName(name)] = atom
                && is_use(*name)
            {
                heads.insert(name.0);
                let argument = atoms.get(position + 1 + index);
                let start = argument.and_then(|it| it.first()).map(|it| tree.item_toks(it).0);
                let dotted = sequence.iter().filter_map(|item| match item {
                    Item::QName(it) if it != name && start.is_some_and(|end| it.0 < end.0) => {
                        Some(tokens.text(file, *it).to_string())
                    }
                    _ => None,
                });
                found.push(Use {
                    name: tokens.text(file, *name).to_string(),
                    mark: if ends_a_pattern(*name, end) { "↦" } else { "" },
                    dotted_before: dotted.collect(),
                    argument: argument.and_then(|it| text_of(it)).unwrap_or_default(),
                });
            }
        }
    }

    let all = (0..tokens.toks.len() as u32).map(TokIx);
    for name in all.filter(|it| part.is_some() && !heads.contains(&it.0) && is_use(*it)) {
        found.push(Use {
            name: tokens.text(file, name).to_string(),
            mark: "",
            argument: String::new(),
            dotted_before: Vec::new(),
        });
    }
    Some(found)
}

/// The tokens of each case's left side.
fn patterns_in(tree: &Cst) -> Vec<RangeInclusive<u32>> {
    let mut found = Vec::new();
    for expr in tree.exprs() {
        let Expr::Seq(items) = expr else { continue };
        for item in items.iter() {
            if let Item::Elim { cases, .. } = item {
                let sides = cases.cases.iter().map(|it| tree.expr_toks(it.lhs));
                found.extend(sides.map(|(first, last)| first.0..=last.0));
            }
        }
    }
    found
}

/// The names that a tuple's or a record's pattern binds in a `let`, a λ or a `do`. A field's label binds nothing.
fn bound_apart_in(tree: &Cst) -> Vec<RangeInclusive<u32>> {
    let mut parts = Vec::new();
    for expr in tree.exprs() {
        match expr {
            Expr::Lam { binders, .. } => parts.extend(binders.iter().flat_map(parts_of_binder)),
            Expr::Let { lhs, .. } => parts.extend(parts_of_let(lhs)),
            Expr::Do(block) => parts.extend(block.items.iter().flat_map(|it| match it {
                Stmt::Bind { binder, .. } => parts_of_binder(binder),
                Stmt::Let { lhs, .. } => parts_of_let(lhs),
                Stmt::Expr(_) => Vec::new(),
            })),
            _ => {}
        }
    }

    let mut names = Vec::new();
    while let Some(part) = parts.pop() {
        // antt takes no other form here: `tuple_pat_elem` in its scope/patterns.rs.
        let Expr::Seq(items) = tree.expr(part) else { continue };
        match &items[..] {
            [Item::Name(name)] => names.push(name.0..=name.0),
            [Item::Tuple { elems, .. }] => parts.extend(elems),
            [Item::RecordLit { fields, .. }] => parts.extend(values_of(fields)),
            _ => {}
        }
    }
    names
}

/// The parts of a binder's pattern, without its type, which may use a `$name`.
fn parts_of_binder(binder: &LamBinder) -> Vec<ExprId> {
    match binder {
        LamBinder::Tuple { elems, .. } => elems.clone(),
        LamBinder::Record { fields, .. } => values_of(fields),
        LamBinder::Annotated { pat, .. } => pat.parts().collect(),
        LamBinder::Name(_)
        | LamBinder::Underscore(_)
        | LamBinder::Implicit { .. }
        | LamBinder::Typed(_) => Vec::new(),
    }
}

fn parts_of_let(lhs: &LetLhs) -> Vec<ExprId> {
    match lhs {
        LetLhs::Tuple { elems, .. } => elems.clone(),
        LetLhs::Record { fields, .. } => values_of(fields),
        LetLhs::Name(_) | LetLhs::Instance(_) => Vec::new(),
    }
}

fn values_of(fields: &[RecField]) -> Vec<ExprId> {
    fields.iter().map(|it| it.val).collect()
}
