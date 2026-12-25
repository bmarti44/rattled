// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! One spelling has one meaning: the refusal of a name, or of a sequence of operators, that could be read in two ways.

use super::ops::{QUALIFIED, Qualified};
use super::*;
use crate::matter::scope::Finding;
use fixity::{Operators, PatElem};

const LOOSEST: Fixity = Fixity {
    assoc: cst::Assoc::Non,
    level: 0,
};

/// The operators of a place but for one.
struct Without<'o, 's, 't>(&'o OpsHere<'s, 't>, Option<OpId>);

impl Operators for Without<'_, '_, '_> {
    fn name(&self, op: OpId) -> &str {
        self.0.name(op)
    }

    fn pattern(&self, op: OpId) -> &[PatElem] {
        self.0.pattern(op)
    }

    fn info(&self, op: OpId) -> OpInfo {
        self.0.info(op)
    }

    fn fixity(&self, op: OpId) -> Option<Fixity> {
        self.0.fixity(op)
    }

    fn starting_with(&self, led: bool, part: &str) -> impl Iterator<Item = OpId> + '_ {
        (self.0.starting_with(led, part)).filter(|op| Some(*op) != self.1)
    }

    fn with_part(&self, part: &str) -> Vec<OpId> {
        let mut all = self.0.with_part(part);
        all.retain(|op| Some(*op) != self.1);
        all
    }

    fn answer_beneath(&self, depth: u32) -> u32 {
        self.0.answer_beneath(depth)
    }
}

/// What is kept of a sequence that other operators may be able to read too.
pub(super) struct ReadAgain {
    items: Vec<SeqItem>,
    /// operators that cannot be used here, and whose parts all stand in the sequence
    unusable: Vec<String>,
}

fn parts(pattern: &[PatElem]) -> impl Iterator<Item = &str> {
    pattern.iter().filter_map(|it| match it {
        PatElem::Part(part) => Some(part.as_str()),
        PatElem::Hole => None,
    })
}

impl Scoper<'_, '_> {
    /// What to keep of `items`, a sequence that began at `watermark`, for [`Self::is_read_in_one_way`]. `None` for nearly every sequence: no part of it is another operator's too.
    pub(super) fn may_be_read_again(
        &self,
        watermark: usize,
        items: &[SeqItem],
    ) -> Option<ReadAgain> {
        let ops = self.ops_at(watermark);
        let shared = |it: &SeqItem| matches!(it, SeqItem::Part { text, .. } if ops.with_part(text).len() > 1);
        let unusable = self.unusable_operators(items);
        (!unusable.is_empty() || items.iter().any(shared)).then(|| ReadAgain {
            items: items.to_vec(),
            unusable,
        })
    }

    /// The word that `item` is, unless it stands in parentheses, where it is a name.
    fn as_a_word(&self, item: &SeqItem) -> Option<(&str, Span)> {
        let at = match item {
            SeqItem::Part { span, .. } => *span,
            SeqItem::Operand(t) => ast!(self).span(*t),
            _ => return None,
        };
        let before = self.src.get(..at.start as usize)?.trim_end();
        let after = self.src.get(at.end as usize..)?.trim_start();
        (!(before.ends_with('(') && after.starts_with(')'))).then(|| (at.text(self.src), at))
    }

    /// The operators that are hidden, refused or declared further down.
    fn operators_in_wait(&self) -> impl Iterator<Item = &str> {
        let hidden = self.hidden.iter().map(|it| it.0.as_str());
        let hidden = hidden.filter(|it| atoms::has_a_hole(it));
        hidden.chain(self.frames.operators_below())
    }

    /// Whether `word` is a part of an operator that cannot be used here.
    pub(super) fn is_a_part_in_wait(&self, word: &str) -> bool {
        self.operators_in_wait()
            .any(|it| atoms::atoms(it).any(|part| part == word))
    }

    /// Those of [`Self::operators_in_wait`] whose parts stand in `items` in their order.
    fn unusable_operators(&self, items: &[SeqItem]) -> Vec<String> {
        let mut all = Vec::from_iter(self.operators_in_wait());
        if all.is_empty() {
            return Vec::new();
        }
        let words = Vec::from_iter(items.iter().filter_map(|it| Some(self.as_a_word(it)?.0)));
        // (a clause is one of the function whose signature stands above it)
        if self.pattern_mode && words.iter().any(|it| self.lookup_pending(it).is_some()) {
            return Vec::new();
        }
        all.retain(|name| {
            let mut left = words.iter();
            atoms::atoms(name).all(|part| left.any(|word| *word == part))
                && fixity::is_operator_name(name)
                && !self.binds_operator(name)
        });
        all.sort_unstable();
        all.dedup();
        all.into_iter().map(String::from).collect()
    }

    /// Refuses a sequence that began at `watermark` and applies the operators `uses`, if it can be read without one of them, or by an operator that cannot be used here.
    #[inline(never)]
    pub(super) fn is_read_in_one_way(
        &self,
        (watermark, span): (usize, Span),
        ReadAgain { items, unusable }: ReadAgain,
        uses: &[(OpId, Vec<Span>)],
    ) -> SResult<()> {
        let mut scratch = Ast::default();
        // (the other readings are never used, so each term in them is this one)
        let blank = scratch.push(span, Tm::Tuple(Vec::new()));
        let bare = |it: &SeqItem| match it {
            SeqItem::Operand(_) => SeqItem::Operand(blank),
            SeqItem::Named(label, _, at) => SeqItem::Named(*label, blank, *at),
            SeqItem::Restrict(_, at) => SeqItem::Restrict(Vec::new(), *at),
            SeqItem::SigmaBinder(all, depth, at, times) => {
                let mut all = all.clone();
                all.iter_mut().for_each(|it| it.ty = blank);
                SeqItem::SigmaBinder(all, *depth, *at, *times)
            }
            it => it.clone(),
        };
        let as_read = Vec::from_iter(items.iter().map(bare));

        let mut all = self.qualified.0[self.qualified.1..].to_vec();
        let first_unusable = QUALIFIED + all.len() as u32;
        all.extend(unusable.iter().map(|name| self.as_if_usable(name)));
        let ops = OpsHere {
            qualified: &all,
            ..self.ops_at(watermark)
        };
        // The operators of the reading without `without`. (A fixity that is missing or not shared stops it, and says that the parts could be read so.)
        let mut read = |without: Option<OpId>, items: &[SeqItem]| {
            ops.answer_beneath(watermark as u32);
            let ops = Without(&ops, without);
            match fixity::resolve(&mut scratch, &ops, items.to_vec(), span, self.stack) {
                Ok(read) => Ok(Some(read.uses)),
                Err(e) if e.kind == ScopeErrorKind::ResourceLimit => Err(ScopeError::from(e)),
                Err(e) => Ok(e.wants_a_fixity().then(Vec::new)),
            }
        };
        let read_by = |uses: &[(OpId, Vec<Span>)], at: Span| {
            let by = uses.iter().find(|it| it.1.contains(&at))?;
            Some(Self::name_spelling(ops.name(by.0)))
        };

        // (a reading without an operator is one for all its uses)
        let first_uses = || {
            let mut seen: Set<OpId> = Set::default();
            uses.iter().filter(move |it| seen.insert(it.0))
        };

        if let Some(one) = unusable.first() {
            let theirs = &all[(first_unusable - QUALIFIED) as usize..];
            let is_a_part = |word| (theirs.iter()).any(|it| parts(&it.pattern).any(|p| p == word));
            let as_a_part = |(it, bare): (&SeqItem, &SeqItem)| match self.as_a_word(it) {
                Some((word, span)) if is_a_part(word) => SeqItem::Part {
                    text: word.to_string(),
                    span,
                },
                _ => bare.clone(),
            };
            let with_theirs = Vec::from_iter(items.iter().zip(&as_read).map(as_a_part));
            for without in std::iter::once(None).chain(first_uses().map(|it| Some(it.0))) {
                let Some(again) = read(without, &with_theirs)? else {
                    continue;
                };
                let by = again.iter().find(|it| it.0.0 >= first_unusable);
                let (name, at) = match by {
                    Some((op, at)) => (ops.name(*op), at.first().copied().unwrap_or(span)),
                    None if again.is_empty() => {
                        let first = atoms::atoms(one).next();
                        let mut words = items.iter().filter_map(|it| self.as_a_word(it));
                        let at = words.find(|it| Some(it.0) == first).map(|it| it.1);
                        (one.as_str(), at.unwrap_or(span))
                    }
                    None => continue,
                };
                return self.finds_cold(at, |_| Finding::ReadByTwoOperators {
                    read_by: read_by(uses, at),
                    could_read: Self::name_spelling(name),
                    that_one_is_refused_here: true,
                    its_levels_clash: false,
                });
            }
        }

        for (op, _) in first_uses() {
            let shared = |part| ops.with_part(part).iter().any(|it| it != op);
            if !parts(ops.pattern(*op)).all(shared) {
                continue;
            }
            // (a section keeps its operator)
            let again = read(Some(*op), &as_read)?;
            let Some(again) = again.filter(|it| it.iter().all(|it| it.0 != *op)) else {
                continue;
            };
            let theirs = (again.iter()).flat_map(|(op, all)| all.iter().map(|at| (*at, *op)));
            let theirs: crate::hash::Map<Span, OpId> = theirs.collect();
            let mut of_this_one = uses.iter().filter(|it| it.0 == *op).flat_map(|it| &it.1);
            let another = of_this_one.find_map(|at| Some((*at, theirs.get(at)?)));
            if let Some((at, other)) = another {
                let could_read = Self::name_spelling(ops.name(*other));
                return self.finds_cold(at, |_| Finding::ReadByTwoOperators {
                    read_by: Some(Self::name_spelling(ops.name(*op))),
                    could_read,
                    that_one_is_refused_here: false,
                    its_levels_clash: false,
                });
            }
        }
        Ok(())
    }

    /// The operator `name`, which cannot be used here, as one that a sequence has written behind a module.
    fn as_if_usable(&self, name: &str) -> Qualified {
        let mut around = self.frames.outward();
        Qualified {
            name: name.to_string(),
            path: None,
            pattern: fixity::pattern(name),
            info: OpInfo {
                // (never looked at)
                head: Head::Placeholder,
                // (without one, a reader still sees an operator)
                fixity: around
                    .find_map(|(at, _)| self.frames.fixity(at, name))
                    .or(Some(LOOSEST)),
                declarable: fixity::Declarable::Import,
                whole: false,
            },
            sites: Vec::new(),
        }
    }

    /// Notes each name by which a declaration, whose text has written the rows of the table of occurrences from `recorded` on, means an item, and which it also binds, elsewhere. Only a host asks for that
    /// ([`crate::session::CheckOptions::read_by_others`]).
    pub(super) fn note_an_item_that_is_bound_too(&mut self, recorded: usize) {
        let rows = &self.resolutions[recorded..];
        let (own, rest): (Vec<&Resolution>, Vec<&Resolution>) =
            (rows.iter()).partition(|row| row.occurrence == row.site.span);
        let sites: Set<Site> = own.iter().map(|row| row.site).collect();
        let word = |row: &Resolution| row.occurrence.text(self.src);
        let mut bound: TextMap<&str, Span> = TextMap::default();
        for row in own {
            // (a constructor shares its name with others, and the type tells which is meant)
            if matches!(row.kind, ResKind::Local(_) | ResKind::Def | ResKind::Lifted) {
                bound.entry(word(row)).or_insert(row.occurrence);
            }
        }
        // (another record's field came by an `open` line, unless it stands behind a dot, or is a label or renamed there)
        let opened = |it: &&&Resolution| it.kind == ResKind::Field && !sites.contains(&it.site);
        for row in rest.iter().filter(opened) {
            let (before, after) = self.src.split_at(row.occurrence.start as usize);
            let after = after[word(row).len()..].trim_start();
            if !before.ends_with('.') && !after.starts_with('=') && !after.starts_with("as ") {
                bound.entry(word(row)).or_insert(row.occurrence);
            }
        }
        let an_item = |row: &Resolution| {
            use ResKind::*;
            matches!(row.kind, Def | Sort | Record | Con | Lifted | Ruleset)
                && !word(row).is_empty()
                && !sites.contains(&row.site)
        };
        let mut found = Vec::new();
        for row in rest.into_iter().filter(|row| an_item(row)) {
            if let Some(at) = bound.get(word(row)) {
                let line = self.lines().line_col(self.src, at.start).0;
                let said = crate::report::bound_elsewhere_note(word(row), line);
                found.push((row.occurrence, said));
            }
        }
        for (at, said) in found {
            self.note(at, said, true);
        }
    }

    /// Refuses `a q.* b` at `at` if the type `q` has a member, or a front end lends a path, that `q.◌*◌` means and that is not `item`, the operator `operator` of the module `q`.
    pub(super) fn leads_to_one_operator(
        &self,
        (q, operator, at): (&str, &str, Span),
        item: GlobalId,
    ) -> SResult<()> {
        let looks = self.globals.looks();
        let a_member = (self.shared(q))
            .filter(|it| self.has_member(*it, operator))
            .is_some_and(|it| looks.con_of(it, operator) != Some(item));
        let lent = self.lent_as(&format!("{q}.{operator}"));
        // (a refused path is refused as such)
        let another = lent.is_some_and(|it| {
            it.read > 1
                && !matches!(it.means, Lent::Refused(_))
                && (it.means != Lent::Global(item) || !it.fields.is_empty())
        });
        match a_member || another {
            true => self.finds_cold(at, |_| Finding::OperatorOfATypeAndOfAModule {
                name: Self::name_spelling(q),
                operator: Self::name_spelling(operator),
            }),
            false => Ok(()),
        }
    }
}
