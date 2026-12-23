// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: taken out of parsed.rs, so that positions.rs reads by it too.

//! What an application consists of, as far as antt's parser can say. That gives a sequence of items, and
//! only the scope says which names in it are operators.

use antt_elab::cst::Item;
use antt_elab::token::Tokens;

/// Any symbol but these constants may be an operator. A word may be one too, but most are arguments, so
/// whoever relies on one has to know that it is none.
pub(crate) fn may_be_operator(file: &str, tokens: &Tokens, item: &Item) -> bool {
    let (Item::Name(name) | Item::QName(name)) = item else {
        return matches!(item, Item::SigmaBinder { .. } | Item::Sys(_));
    };
    let last = tokens.text(file, *name).rsplit('.').next().unwrap_or("");
    !last.starts_with(|it: char| it.is_alphanumeric() || matches!(it, '_' | '$'))
        && !["⊤", "⊥", "[]"].contains(&last)
}

/// The head and each argument, with the projections behind it. `f {l}` gives a level, and no argument.
pub(crate) fn atoms(items: &[Item]) -> impl DoubleEndedIterator<Item = &[Item]> {
    let atoms = items.chunk_by(|_, next| matches!(next, Item::Proj(_)));
    atoms.filter(|atom| !matches!(atom, [Item::Levels { .. }]))
}
