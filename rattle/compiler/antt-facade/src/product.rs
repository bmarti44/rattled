// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: positions.rs sees the prefix, a λ in a λ goes on from its positions, and only a condition's has some.

//! The form of a term, from antt's parser alone.

use std::ops::Range;

use antt_elab::cst::Binder;
use antt_elab::cst::Cst;
use antt_elab::cst::Decl;
use antt_elab::cst::Expr;
use antt_elab::cst::Item;
use antt_elab::cst::LamBinder;
use antt_elab::cst::Stmt;
use antt_elab::layout::layout;
use antt_elab::parse::parse;
use antt_elab::token::ESCAPE_OPEN;
use antt_elab::token::TokIx;
use antt_elab::token::lex;
use antt_terms::StackBudget;

use crate::stacks::on_large_stack;

pub(crate) const PREFIX: &str = "it =\n ";

/// antt's parser reads only files, so a term is read as a definition's body. Each line gains a space,
/// since one at column 0 would start another definition.
pub(crate) fn as_file(term: &str) -> String {
    format!("{PREFIX}{}", term.replace('\n', "\n "))
}

/// Whether a name in the term may have this in it. One with an escape isn't spelled as it is written.
pub(crate) fn may_spell(term: &str, part: &str) -> bool {
    term.contains(part) || term.contains(ESCAPE_OPEN)
}

/// Where in the term an offset in that file is.
fn in_term(file: &str, offset: u32) -> usize {
    let before = file.bytes().take(offset as usize).skip(PREFIX.len());
    before.filter(|byte| *byte != b'\n').count()
}

/// The parts of `λ variable. A × B × ..`. The body is split at each outermost `×`, whatever
/// other operators it has. A text of another form has no factors.
#[derive(Default)]
pub struct Product {
    variable: String,
    factors: Vec<Factor>,
}

struct Factor {
    /// The name that it starts with, or else empty.
    head: String,
    bytes: Range<usize>,
}

impl Product {
    pub fn new(text: &str) -> Product {
        let file = as_file(text);
        on_large_stack(move |stack| read(&file, stack).unwrap_or_default())
    }

    pub fn variable(&self) -> &str {
        &self.variable
    }

    pub fn count(&self) -> usize {
        self.factors.len()
    }

    pub fn head(&self, index: usize) -> &str {
        &self.factors[index].head
    }

    pub fn start(&self, index: usize) -> usize {
        self.factors[index].bytes.start
    }

    pub fn end(&self, index: usize) -> usize {
        self.factors[index].bytes.end
    }
}

/// Whether a spec binds this name anywhere but at this position of a condition. A condition is a λ that is
/// an argument of the spec's own term. A λ that it gives goes on from its positions, since `λ a. λ b. t` is
/// `λ a b. t`. Whatever else binds the name has no position: any other λ, such as one inside a condition,
/// one that is applied at once or a `let`'s value, and a `let`, a pattern, a quantifier, or a record type's
/// field that a later one reads. It reads the text as a snippet at column 0, and finds no binders if that
/// doesn't parse.
pub fn binds_elsewhere(text: &str, name: &str, position: usize) -> bool {
    has_binder_beside(text, name, position, Place::Term)
}

/// The same for a model's function, where only the outermost λ has positions.
pub fn model_binds_elsewhere(text: &str, name: &str, position: usize) -> bool {
    has_binder_beside(text, name, position, Place::Behind(0))
}

/// Where an expression stands, which says what positions the binders have if it is a λ.
#[derive(Clone, Copy)]
enum Place {
    /// It has none, and neither has anything in it.
    Nowhere,
    /// It has none, but it is a spec's own term, so a λ among its arguments has some.
    Term,
    /// It is such an argument.
    Argument,
    /// It is what a λ with positions gives, behind so many binders.
    Behind(usize),
}

fn has_binder_beside(text: &str, name: &str, position: usize, whole: Place) -> bool {
    // This only saves parsing. A pattern counts as `_`.
    if name != "_" && !may_spell(text, name) {
        return false;
    }

    let file = as_file(text);
    let name = name.to_string();

    on_large_stack(move |stack| {
        let binders = all_binders(&file, whole, stack).unwrap_or_default();
        binders
            .iter()
            .any(|(at, bound)| *bound == name && *at != Some(position))
    })
}

/// Each name that is bound, with its position if it has one. The whole text stands at `whole`.
fn all_binders(
    file: &str,
    whole: Place,
    stack: StackBudget,
) -> Option<Vec<(Option<usize>, String)>> {
    let tokens = layout(file, lex(file).ok()?).ok()?;
    let tree = parse(file, &tokens, stack).ok()?;
    let spelling = |token: &TokIx| tokens.text(file, *token);

    // A parent comes after its children, so in reverse order a place is known when it is needed.
    let mut places = vec![Place::Nowhere; tree.exprs().len()];
    for decl in &tree.file {
        if let Decl::Def { body, .. } = tree.decl(*decl) {
            places[body.0 as usize] = whole;
        }
    }
    let mut found = Vec::new();
    for (index, expr) in tree.exprs().iter().enumerate().rev() {
        for place in binding_places(&tree, expr, &spelling) {
            // Before a `=`, it's the label of a field or of an argument.
            let is_label = |it: u32| place.contains(&(it + 1)) && spelling(&TokIx(it + 1)) == "=";
            let names = place.clone().filter(|it| !is_label(*it));
            found.extend(names.map(|it| (None, spelling(&TokIx(it)).to_string())));
        }

        let place = places[index];
        match expr {
            Expr::Lam { binders, body, .. } => {
                let names = binders.iter().flat_map(|binder| match binder {
                    LamBinder::Name(name) => vec![spelling(name)],
                    LamBinder::Typed(typed) => typed.names.iter().map(spelling).collect(),
                    _ => vec!["_"],
                });
                let mut position = match place {
                    Place::Nowhere | Place::Term => None,
                    Place::Argument => Some(0),
                    Place::Behind(count) => Some(count),
                };
                for name in names {
                    found.push((position, name.to_string()));
                    position = position.map(|it| it + 1);
                }
                places[body.0 as usize] = position.map_or(place, Place::Behind);
            }
            Expr::Let { body, .. } | Expr::Unfold { body, .. } => places[body.0 as usize] = place,
            Expr::Seq(items) => match (&items[..], place) {
                ([Item::Paren { inner, .. } | Item::Tail(inner)], _) => {
                    places[inner.0 as usize] = place
                }
                (_, Place::Nowhere | Place::Behind(_)) => {}
                (_, Place::Term | Place::Argument) => {
                    // Each factor of a product is its first item, applied to the others.
                    let mut is_first = true;
                    for item in items {
                        if let Item::Paren { inner, .. } | Item::Tail(inner) = item {
                            places[inner.0 as usize] = match is_first {
                                true => Place::Term,
                                false => Place::Argument,
                            };
                        }
                        // Each case may hold a triple, and so may a binder's type.
                        if let Item::Elim { cases, .. } = item {
                            for case in &cases.cases {
                                places[case.body.0 as usize] = Place::Term;
                            }
                        } else if let Item::SigmaBinder { binder, .. } = item {
                            places[binder.ty.0 as usize] = Place::Term;
                        }
                        is_first = matches!(item, Item::Times(_) | Item::SigmaBinder { .. });
                    }
                }
            },
            Expr::Pi { cod, .. } | Expr::Arrow { cod, .. } => {
                if let Place::Term | Place::Argument = place {
                    places[cod.0 as usize] = Place::Term;
                    // So may what an arrow assumes, with a name or without.
                    if let Expr::Arrow { dom, .. } = expr {
                        places[dom.0 as usize] = Place::Term;
                    } else if let Expr::Pi { binders, .. } = expr {
                        for binder in binders {
                            if let Binder::Typed(it) | Binder::Implicit(it) = binder {
                                places[it.ty.0 as usize] = Place::Term;
                            }
                        }
                    }
                }
            }
            Expr::Do(_) => {}
        }
    }
    Some(found)
}

/// The tokens in which an expression itself binds names, but for a λ's plain ones and for dimensions.
fn binding_places<'a>(
    tree: &Cst,
    expr: &Expr,
    spelling: &dyn Fn(&TokIx) -> &'a str,
) -> Vec<Range<u32>> {
    let mut places = Vec::new();
    let mut add = |first: TokIx, end: TokIx| places.push(first.0..end.0);
    match expr {
        Expr::Lam { binders, .. } => binders.iter().for_each(|binder| match binder {
            LamBinder::Name(_) | LamBinder::Underscore(_) | LamBinder::Typed(_) => {}
            LamBinder::Implicit { open, close, .. }
            | LamBinder::Tuple { open, close, .. }
            | LamBinder::Record { open, close, .. } => add(*open, *close),
            LamBinder::Annotated { open, colon, .. } => add(*open, *colon),
        }),
        Expr::Let { kw, ty, eq, .. } => add(*kw, ty.map_or(*eq, |it| it.0)),
        Expr::Do(block) => block.items.iter().for_each(|statement| match statement {
            Stmt::Bind { arrow, .. } => add(tree.stmt_toks(statement).0, *arrow),
            Stmt::Let { kw, ty, eq, .. } => add(*kw, ty.map_or(*eq, |it| it.0)),
            Stmt::Expr(_) => {}
        }),
        Expr::Pi { binders, .. } => binders.iter().for_each(|binder| match binder {
            Binder::Typed(it) | Binder::Implicit(it) => add(it.open, it.colon),
            Binder::Cof { .. } => {}
        }),
        Expr::Seq(items) => items.iter().for_each(|item| match item {
            Item::SigmaBinder { binder, .. } => add(binder.open, binder.colon),
            Item::Elim { cases, .. } => (cases.cases.iter())
                .for_each(|case| add(tree.expr_toks(case.lhs).0, case.mapsto)),
            Item::RecTy { fields, close, .. } => fields.iter().for_each(|field| {
                let mut behind = tree.expr_toks(field.val).1.0 + 1..close.0;
                let (place, name) = (field.binder(), spelling(&field.binder()));
                // With a projection behind it, as in `x.now`, a name is still one token.
                let is_it = |token: &str| token == name || token.split('.').next() == Some(name);
                if behind.any(|it| is_it(spelling(&TokIx(it)))) {
                    add(place, TokIx(place.0 + 1));
                }
            }),
            _ => {}
        }),
        Expr::Unfold { .. } | Expr::Arrow { .. } => {}
    }
    places
}

fn read(file: &str, stack: StackBudget) -> Option<Product> {
    let tokens = layout(file, lex(file).ok()?).ok()?;
    let tree = parse(file, &tokens, stack).ok()?;
    let span = |token: TokIx| tokens.toks[token.0 as usize].span;

    let [only] = tree.file[..] else {
        return None;
    };
    let Decl::Def { body, wh: None, .. } = tree.decl(only) else {
        return None;
    };
    let Expr::Lam { binders, body, .. } = tree.expr(*body) else {
        return None;
    };
    let ([LamBinder::Name(variable)], Expr::Seq(items)) = (binders.as_slice(), tree.expr(*body))
    else {
        return None;
    };

    // A later factor could mention such a binder.
    if items
        .iter()
        .any(|item| matches!(item, Item::SigmaBinder { .. }))
    {
        return None;
    }

    let mut factors = Vec::new();
    for items in items.split(|item| matches!(item, Item::Times(_))) {
        let (first, last) = (
            tree.item_toks(items.first()?).0,
            tree.item_toks(items.last()?).1,
        );
        factors.push(Factor {
            head: head(&tree, items)
                .map_or("", |name| tokens.text(file, name))
                .to_string(),
            bytes: in_term(file, span(first).start)..in_term(file, span(last).end),
        });
    }
    Some(Product {
        variable: tokens.text(file, *variable).to_string(),
        factors,
    })
}

fn head<'c>(tree: &'c Cst, mut items: &'c [Item]) -> Option<TokIx> {
    while let [Item::Paren { inner, .. }] = items
        && let Expr::Seq(inner) = tree.expr(*inner)
        && !inner.iter().any(|item| matches!(item, Item::Times(_)))
    {
        items = inner;
    }

    match items {
        [Item::Name(name), ..] => Some(*name),
        _ => None,
    }
}
