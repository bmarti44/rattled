// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: an error at the step limit says what to do, and one about a false goal
// begins with the values that show it.

//! The words of an error.

use antt_elab::elab::error::ElabError;
use antt_elab::elab::error::Limit;
use antt_elab::elab::forms::grind::told::Finding as GrindFinding;
use antt_elab::elab::forms::grind::told::TermAt;
use antt_elab::elab::forms::omega::Finding;
use antt_elab::elab::forms::omega::WayStep;
use antt_elab::matter::Added;
use antt_elab::matter::ShownTerm;
use antt_elab::message::Message;
use antt_elab::message::antt_syntax;
use antt_elab::report::Goal;
use antt_text::show::Node;

/// `is_written` says whether the text at fault is an author's, and not the compiler's.
pub(crate) fn explain(error: &ElabError, is_written: bool) -> String {
    let said = failed_field(&error.message).or_else(|| shown_false(error, is_written));
    let mut said = said.unwrap_or_else(|| error.lines(0).join("\n"));
    if let Some(Limit::Steps | Limit::Toil) = error.limit {
        said.push_str("\nno option raises that limit; split the proof, or if the compiler wrote it, the function or the crate");
    }
    said
}

/// For a probe, `{! term !}`, it also says why the term doesn't fit.
pub(crate) fn explain_hole(goal: &Goal) -> String {
    let ty = goal.computed.clone().unwrap_or_else(|| goal.goal_text());
    let mut lines = vec![format!("this hole needs `{ty}`")];

    if let Some(error) = goal.probe_error() {
        lines.push(format!("the term in it doesn't fit: {error}"));
    } else if let Some(rest) = goal.probe.as_ref().and_then(|it| it.unchecked.as_ref()) {
        lines.push(format!("the term in it may fit; {rest}"));
    }
    lines.push(goal.context_text());
    lines.join("\n")
}

/// Says which field of a goal `omega` failed on, more briefly than antt does.
fn failed_field(message: &Message) -> Option<String> {
    let finding = message.matter()?.by_a_tactic()?.as_a()?;
    let Finding::GoalDoesNotFollow { fails_at, read, .. } = finding else {
        return None;
    };
    let goal = read.part.as_ref()?;

    let fields = Vec::from_iter(goal.way.iter().filter_map(|step| match step {
        WayStep::Field { name } => Some(name.spelled()),
        _ => None,
    }));
    let name = fields.iter().rfind(|name| name.parse::<usize>().is_err())?;
    let mut lines = vec![format!(
        "`omega` can't prove `{name}`: {}",
        show(message, &goal.shown)
    )];

    let values = fails_at
        .iter()
        .map(|it| format!("{} = {}", show(message, &it.atom), it.value));
    if !fails_at.is_empty() {
        lines.push(format!(
            "possible counterexample: {}",
            Vec::from_iter(values).join(", ")
        ));
    }

    lines.push(format!(
        "to prove it by hand, fill the field `{}`",
        fields.join(".")
    ));
    Some(lines.join("\n"))
}

/// Of a goal that `grind` or `grind_qf` has shown to be false, it first says for which values. antt's advice is to
/// change the statement or bring in a hypothesis. That is left out below a call of the compiler's, since the code may
/// be what is wrong, and antt doesn't see it.
fn shown_false(error: &ElabError, is_written: bool) -> Option<String> {
    let finding = error.message.matter()?.by_a_tactic()?.as_a()?;
    let GrindFinding::GoalFails { at, .. } = finding else {
        return None;
    };
    let mut lines = Vec::from_iter(false_for(&error.message, &at.values, at.more > 0));
    lines.extend(if is_written {
        error.lines(0)
    } else {
        error.lines_of_what_was_found(0, &|_| None)
    });
    Some(lines.join("\n"))
}

/// Such as `the goal is false for low = 255, high = 1`. Terms that aren't variables or their fields are left to antt's
/// sentence. antt may leave out some terms that have a value, and then `has_others` is true.
fn false_for(message: &Message, values: &[TermAt], has_others: bool) -> Option<String> {
    let of_variables = values
        .iter()
        .filter_map(|it| Some((variable(&it.term)?, show(message, &it.value))));
    let paths = Vec::from_iter(of_variables);
    let said = paths.iter().map(|(path, value)| {
        let (path, name) = names_of(path);
        let is_shared = paths.iter().filter(|it| names_of(&it.0).1 == name).count() > 1;
        format!("{} = {value}", if is_shared { path } else { name })
    });
    let said = Vec::from_iter(said);
    let others = if has_others { ", and others" } else { "" };
    (!said.is_empty()).then(|| format!("the goal is false for {}{others}", said.join(", ")))
}

/// A variable's name as a printed goal has it, which leaves out `known`, and as the source does.
fn names_of(path: &str) -> (&str, &str) {
    let path = path.strip_prefix("known.").unwrap_or(path);
    match path.split_once('.') {
        Some((step, name)) if step == "args" || step.starts_with("loop-") => (path, name),
        _ => (path, path),
    }
}

/// The whole path of a variable or a field of one, where antt may show only its beginning.
fn variable(term: &ShownTerm) -> Option<String> {
    let (ShownTerm::Term(term) | ShownTerm::Clipped(term, _)) = term else {
        return None;
    };
    let mut node = term.node(term.root());
    while let Node::Proj(of, _) = node {
        node = term.node(*of);
    }
    let whole = ShownTerm::Term(term.clone());
    matches!(node, Node::Var(..)).then(|| antt_syntax::part(&whole.part()).into_owned())
}

/// Shows what `term` computes to, if the message has that.
fn show(message: &Message, term: &ShownTerm) -> String {
    let mut pairs = message.added().iter().flat_map(|added| match added {
        Added::LongTermsAreShownComputed { terms, .. }
        | Added::WhatShortTermsComputeTo { terms, .. } => terms.as_slice(),
        _ => &[],
    });

    let computed = pairs.find(|pair| pair.stated == *term);
    antt_syntax::part(&computed.map_or(term, |pair| &pair.computed).part()).into_owned()
}
