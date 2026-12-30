// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// By the Rattled project. Time individual tactic attempts in this trial.

//! The core of the elaborator (docs/elaborator/crates.md): from the tree of a group to the parts that the kernel is given, or to a
//! refusal as data.
//! Each rule is a method of `El`. A comparison solves a blank only where the solution is forced, and what cannot be told yet waits
//! (wait.rs).
//! One run over a group decides whether it is admitted. A group that was read as a sketch and met no hole is read anew as finished text.
//! Further runs find the words of a refusal, one of them by guessing what is left open; none admits a declaration (drive.rs).
//! Comments cite docs/elaborator/: "s4 §4.5" is a chapter and its section, "matches 11.8" a section of matches/.
//!
//! Words: a *blank* is a metavariable, and a *stand-in* a blank in the place of a term whose check is postponed. A *walk* is one run of
//! the unifier over a pair. The *horizon* is the end of a text, where all that is postponed gets every means, and a postponed term its
//! *last word*: what it does if nothing else decides it. A *sketch* is a group with a hole in its text. Text is *owed* until the kernel
//! has been asked about it; a recursive call is *served* by its hypothesis. The *wire* is the byte format in which parts go to the
//! kernel, and the *copy* is the evaluator of antt-values.
//! A *holder* is the definition that has the body of an abstract function, a *twin* an `abbrev` over just the parameters that it uses,
//! and a *guest* text that a plug-in has had read.
#![forbid(unsafe_code)]
#![allow(clippy::type_complexity)]

#[cfg(test)]
extern crate self as antt_refiner;

mod ahead;
mod audit;
mod block;
mod call;
mod con;
mod cube;
mod cx;
mod data;
mod data_cons;
mod data_faces;
mod decl;
mod derived;
mod determined;
mod drive;
mod ends;
mod face;
mod fit;
mod former;
mod head;
mod hole;
mod hover;
mod items;
mod keys;
mod lam;
mod lead;
mod levels;
mod lift;
mod literal;
mod look;
mod matches;
mod open;
mod pass;
mod pattern;
mod record;
mod record_decl;
mod reread;
mod rules;
mod seal;
mod section;
mod skeleton;
mod solver;
mod task;
mod text;
mod told;
mod unify;
mod wait;

pub use drive::{Items, Worker, group, limit_of};
pub use reread::{LeftOut, Reread, There, reread};
pub use solver::Solver;
pub use task::{
    has_one_element_at_sight, holds_data, holds_types, is_a_statement_at_sight, is_plainly_data,
    may_hold_data,
};

use antt_tree::call::Tactics;
use antt_tree::looks::Looks;
use antt_tree::made::Mode;
use antt_tree::{Finding, Place, Tree};
use antt_values::{Machine, Name, Node, Tm, Val};
use cx::{Ambient, Called, Cx, Named};
use rules::{Goal, Sort};

type Res<T = ()> = Result<T, Finding>;

/// A term that has been built, and its value if that is at hand (else `Val::NONE`).
#[derive(Clone, Copy)]
struct Out {
    tm: Tm,
    val: Val,
}

impl Out {
    fn term(tm: Tm) -> Out {
        let val = Val::NONE;
        Out { tm, val }
    }
}

/// One run over one group.
struct El<'a, 'h> {
    m: &'a mut Machine<'h>,
    tree: &'a Tree,
    looks: &'a dyn Looks,
    /// the same, for the looks that each group takes again of what is found aside (ends.rs)
    sees: &'a dyn Looks,
    tactics: &'a dyn Tactics,
    mode: &'a Mode,
    /// this run is made for a refusal's words
    wording: bool,
    /// this run guesses what nothing forces, for notes alone
    guessing: bool,
    /// a hole is written in the group's text
    sketch: bool,
    /// comparisons with nothing open may be left to the kernel
    leaves: bool,

    /// the first refusal for what was not admitted that a rule has passed over
    rests_on: Option<Finding>,
    names: cx::Names,
    read: text::Reading,
    /// the kernel's names for the tree's; 0 until asked
    spelled: Vec<Name>,
    w: wait::Waiting,
    told: told::Told,
    levels: levels::State,
    items: items::State,
    calls: call::State,
    decls: decl::State,
    faces: face::State,
    now: wait::Now,
    records: record::State,
    lifts: lift::State,
    skeletons: skeleton::Skeletons,
    looked: look::State,
    ends: ends::State,
    keys: keys::State,
    matches: matches::State,
    tasks: task::State,
    unifier: unify::State,
}

/// The run ends with no verdict on the text.
fn declined<T>(at: Place, why: &'static str) -> Res<T> {
    Err(Finding::declined(at, why))
}

impl El<'_, '_> {
    fn mk(&mut self, node: Node<'_>) -> Tm {
        self.m.out().mk(node)
    }

    /// The kernel's name of this spelling.
    fn name(&mut self, n: antt_tree::Name) -> Name {
        if self.spelled[n.ix()] == Name(0) {
            self.spelled[n.ix()] = self.m.name(self.tree.name(n));
        }
        self.spelled[n.ix()]
    }

    /// With its value. The term's check has held.
    fn valued(&mut self, cx: Cx, out: Out) -> Out {
        match out.val {
            Val::NONE => Out {
                val: self.later(cx, out.tm),
                ..out
            },
            _ => out,
        }
    }
}

// Temporary trial for a few named proof groups. Collect a local timeline in the
// elaborating thread. Events are nested. Never add the elapsed times together.
pub mod trace_trial {
    use std::cell::RefCell;
    use std::fmt::Write as _;
    use std::sync::{
        OnceLock,
        atomic::{AtomicUsize, Ordering},
    };
    use std::time::Instant;

    use antt_tree::call::{Answer, Said};
    use antt_tree::{Place, Tree};

    const LIMIT: usize = 16384;

    struct Frame {
        name: String,
        id: usize,
        from: Instant,
        text: String,
        events: usize,
        omitted: usize,
        next: usize,
    }
    thread_local! {static LOCAL:RefCell<Option<Frame>>=const{RefCell::new(None)};}
    fn enabled() -> bool {
        static ENABLED: OnceLock<bool> = OnceLock::new();
        *ENABLED.get_or_init(|| std::env::var_os("RATTLED_PROOF_TIMES").is_some_and(|v| v == "1"))
    }
    fn matches(name: &str) -> bool {
        [
            "values-known-product-overflow_sub-zeros",
            "values-known-product-overflow_mul-result",
            "scope-bound-sharing-fixed-impl-Scope-a-bound_on_fixed-new-bound-requires",
            "headers-type_definition-impl-Variants-a-mark_default-returns-clause-variants",
            "scope-capture-written_method-loop-index-preserved",
            "wide_ln",
            "small_ln",
            "long_ln",
            "Proceeds-dispatch",
            "Proceeds-vdsoBody",
            "Proceeds-doSyscall",
        ]
        .contains(&name)
            || [
                "slice-copies-impl-ToAsciiCase-for-a-u8-to_ascii_",
                "io-adapters-impl-Read-for-Take-R-read_to_end-append_rest",
            ]
            .iter()
            .any(|key| name.starts_with(key))
    }
    fn word(name: &str) -> String {
        name.chars()
            .map(|c| {
                if c.is_ascii_alphanumeric() || matches!(c, '_' | '.' | '-') {
                    c
                } else {
                    '?'
                }
            })
            .collect()
    }
    pub struct Group(Option<Frame>);
    pub fn group(tree: &Tree) -> Option<Group> {
        if !enabled() {
            return None;
        }
        static SERIAL: AtomicUsize = AtomicUsize::new(1);
        let name = tree.name(tree[tree.root()].name.name);
        let next = matches(name).then(|| Frame {
            name: word(name),
            id: SERIAL.fetch_add(1, Ordering::Relaxed),
            from: Instant::now(),
            text: String::new(),
            events: 0,
            omitted: 0,
            next: 1,
        });
        LOCAL.with(|slot| {
            if next.is_none() && slot.borrow().is_none() {
                return None;
            }
            Some(Group(slot.replace(next)))
        })
    }
    impl Drop for Group {
        fn drop(&mut self) {
            use std::io::Write as _;
            if let Some(log) = LOCAL.with(|slot| slot.replace(self.0.take())) {
                let elapsed = log.from.elapsed().as_micros();
                let pid = std::process::id();
                let out = format!(
                    "attempt-v2 {pid} {} group {} {} {} {elapsed}\n{}attempt-v2 {pid} {} end\n",
                    log.id, log.name, log.events, log.omitted, log.text, log.id
                );
                let _ = std::io::stderr().lock().write_all(out.as_bytes());
            }
        }
    }
    impl Frame {
        fn event(&mut self, args: std::fmt::Arguments) {
            if self.events >= LIMIT {
                self.omitted += 1;
                return;
            }
            self.events += 1;
            let _ = writeln!(
                self.text,
                "attempt-v2 {} {} {} {}",
                std::process::id(),
                self.id,
                self.from.elapsed().as_micros(),
                args
            );
        }
    }
    pub struct Span {
        frame: usize,
        id: usize,
    }
    impl Span {
        pub fn begin(
            kind: &str,
            row: u32,
            slot: usize,
            n: usize,
            at: Place,
            label: &str,
            flags: u32,
        ) -> Self {
            if enabled()
                && let Some(value) = LOCAL.with(|f| {
                    let mut held = f.borrow_mut();
                    let frame = held.as_mut()?;
                    let id = frame.next;
                    frame.next += 1;
                    frame.event(format_args!(
                        "begin {id} {kind} {row} {slot} {n} {} {} {} {flags}",
                        at.start,
                        at.end,
                        word(label)
                    ));
                    Some(Self {
                        frame: frame.id,
                        id,
                    })
                })
            {
                return value;
            }
            Self::off()
        }
        pub fn off() -> Self {
            Self { frame: 0, id: 0 }
        }
        pub fn phase(&self, stage: &str) {
            if self.id != 0 {
                LOCAL.with(|f| {
                    if let Some(frame) = f.borrow_mut().as_mut()
                        && frame.id == self.frame
                    {
                        frame.event(format_args!("phase {} {stage}", self.id));
                    }
                });
            }
        }
        pub fn answer(&mut self, a: &Answer) {
            let result = match a.said {
                Said::Term(_) => "term",
                Said::No(_) => "no",
                Said::Declined(_) => "declined",
                Said::Limit(_) => "limit",
            };
            self.finish(result, a.steps);
        }
        pub fn finish(&mut self, outcome: &str, steps: u64) {
            if self.id != 0 {
                LOCAL.with(|f| {
                    if let Some(frame) = f.borrow_mut().as_mut()
                        && frame.id == self.frame
                    {
                        frame.event(format_args!("end {} {outcome} {steps}", self.id));
                    }
                });
                self.id = 0;
            }
        }
    }
    impl Drop for Span {
        fn drop(&mut self) {
            self.finish("abandoned", 0);
        }
    }
    pub fn event(row: u32, at: Place, what: &str) {
        if enabled() {
            LOCAL.with(|f| {
                if let Some(frame) = f.borrow_mut().as_mut() {
                    frame.event(format_args!("event {row} {} {} {what}", at.start, at.end));
                }
            });
        }
    }
}
