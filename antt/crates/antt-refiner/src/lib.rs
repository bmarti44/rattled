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

    const LIMIT: usize = 32768;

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
        static NAMES: &[&str] = &[
            "Proceeds-dispatch",
            "Proceeds-doSyscall",
            "Proceeds-vdsoBody",
            "body-decimal-fraction-loop-byte-preserved",
            "body-sizes-impl-BodyScope-a-dyn_has-head-2-requires",
            "body-sizes-impl-BodyScope-a-dyn_has-loop-bound-preserved",
            "body-value-known_arguments-returns",
            "body-value-pad-loop-arguments-preserved",
            "collect-blocks-impl-Blocks-next_module-loop-module-preserved",
            "definitions-impl-Definitions-impls-loop-id-preserved",
            "definitions-impl-Definitions-impls_with-loop-id-preserved",
            "definitions-impl-Definitions-is_member_elsewhere-loop-other-preserved",
            "definitions-impl-Definitions-is_member_elsewhere-present_impl-requires",
            "definitions-members-impl-Scope-a-add_inherent_methods-add_lent_methods-requires-clause-is_trait",
            "definitions-members-impl-Scope-a-add_inherent_methods-loop-bounding-preserved",
            "definitions-members-impl-Scope-a-add_inherent_methods-loop-id-preserved",
            "definitions-members-impl-Scope-a-add_trait_methods-loop-id-preserved",
            "definitions-members-impl-Scope-a-find_by_reference-impl_may_apply-requires-clause-is_impl",
            "definitions-members-impl-Scope-a-find_by_reference-loop-id-2-preserved",
            "definitions-members-impl-Scope-a-find_by_reference-loop-id-preserved",
            "definitions-members-impl-Scope-a-find_by_reference-present-requires",
            "definitions-members-impl-Scope-a-find_member-impl_may_apply-requires-clause-is_impl",
            "definitions-members-impl-Scope-a-find_member-implies-requires-clause-given",
            "definitions-members-impl-Scope-a-find_member-loop-bounding-preserved",
            "definitions-members-impl-Scope-a-find_member-loop-id-preserved",
            "definitions-members-impl-Scope-a-find_member-loop-id-then-is_none-preserved",
            "definitions-members-impl-Scope-a-find_member-loop-id-then-is_none-preserved-2",
            "definitions-members-impl-Scope-a-find_member-loop-id-then-not-is_empty-preserved",
            "definitions-members-impl-Scope-a-find_member-present-requires",
            "definitions-members-impl-Scope-a-find_unsized_in_scope-loop-id-preserved",
            "definitions-members-impl-Scope-a-find_unsized_member-impl_may_apply-requires-clause-is_impl",
            "definitions-members-impl-Scope-a-find_unsized_member-loop-id-preserved",
            "definitions-members-impl-Scope-a-has_in_scope-loop-fact-preserved",
            "definitions-members-impl-Scope-a-has_in_scope-matches!head-requires",
            "definitions-members-impl-Scope-a-is_in_use-loop-other-preserved",
            "definitions-members-impl-Scope-a-may_implement-child-requires",
            "definitions-members-impl-Scope-a-may_implement-impl_may_apply-requires-clause-is_impl",
            "definitions-members-impl-Scope-a-may_implement-implies-requires-clause-given",
            "definitions-members-impl-Scope-a-may_implement-implies-then-are_same-requires-clause-given",
            "definitions-members-impl-Scope-a-may_implement-loop-bounding-preserved",
            "definitions-members-impl-Scope-a-may_implement-loop-fact-preserved",
            "definitions-members-impl-Scope-a-may_implement-loop-id-preserved",
            "definitions-members-impl-Scope-a-push_declared-children_at-requires",
            "definitions-members-impl-Scope-a-push_declared-head_at-then-eq-requires",
            "definitions-members-impl-Scope-a-push_declared-loop-declared-preserved",
            "definitions-members-impl-Scope-a-push_method-returns",
            "definitions-members-impl-Scope-a-push_trait-returns",
            "definitions-members-impl-Scope-a-trait_assumed_by-are_same-requires",
            "definitions-members-impl-Scope-a-trait_assumed_by-loop-fact-preserved",
            "definitions-members-impl-Scope-a-trait_assumed_by-returns-then-are_same",
            "definitions-members-impl-Scope-a-traits_bounding-child-requires",
            "definitions-members-impl-Scope-a-traits_bounding-head-requires",
            "definitions-members-impl-Scope-a-traits_bounding-loop-bound-preserved",
            "definitions-members-impl-Scope-a-traits_bounding-loop-fact-preserved",
            "definitions-named_traits-impl-Definitions-name_traits-loop-pair-preserved",
            "definitions-named_traits-shared_traits-loop-module-preserved",
            "definitions-needs_of-loop-interface-preserved",
            "definitions-supertraits-push_supertraits-loop-part-preserved",
            "headers-declared_uses-loop-path-preserved",
            "headers-families-assume_clause-returns-clause-bounds",
            "headers-families-check_repeated-follows_from-requires-clause-bound",
            "headers-families-check_repeated-loop-clause-preserved",
            "headers-families-own_bound-loop-index-preserved",
            "headers-families-push_plain-returns",
            "headers-families-push_witnesses-intern_bound-requires",
            "headers-families-push_witnesses-loop-bound-preserved",
            "headers-families-unassumed-loop-subject-preserved",
            "headers-families-written_clauses-assume_bound-requires-clause-subject",
            "headers-families-written_clauses-loop-subject-preserved",
            "headers-families-written_clauses-loop-subject-preserved-2",
            "headers-families-written_clauses-written_clause-requires-clause-subject",
            "headers-function-assume_in_inputs-assume_pointers_unconditional-requires-clause-has",
            "headers-function-assume_in_inputs-loop-ty-preserved",
            "headers-impls-are_parameters-loop-ty-preserved",
            "headers-impls-are_parameters-matches!head-requires",
            "headers-impls-mentions_item_of-loop-walk-preserved",
            "headers-intrinsic-classify_all-head-requires",
            "headers-intrinsic-classify_all-loop-ty-preserved",
            "headers-linked-linked_type-loop-below-preserved",
            "headers-linked-linked_type-loop-library-preserved",
            "headers-negative-heads_of-head-requires",
            "headers-negative-heads_of-loop-term-preserved",
            "headers-negative-is_declared-apply-declared-2-requires-clause-declared",
            "headers-negative-is_declared-apply-declared-requires-clause-declared",
            "headers-negative-is_declared-loop-parameter-preserved",
            "headers-negative-is_declared-loop-written-preserved",
            "headers-negative-is_unconditional-apply-bound-requires-clause-declared",
            "headers-negative-is_unconditional-loop-parameter-preserved",
            "headers-opaque-opaque_impls-loop-marker-preserved",
            "headers-opaque-opaque_impls-loop-part-preserved",
            "headers-sizes-has_argument_among-loop-argument-preserved",
            "headers-sizes-has_argument_among-matches!head-requires",
            "headers-sizes-has_impl-loop-id-preserved",
            "headers-sizes-has_impl-present-requires",
            "headers-sizes-has_impl-present_impl-requires",
            "headers-sizes-own_bounds-children_at-requires",
            "headers-sizes-own_bounds-head_at-requires",
            "headers-sizes-own_bounds-loop-parameter-preserved",
            "headers-sizes-push_wide-loop-form-preserved",
            "headers-sizes-wide_heads-loop-walk-preserved",
            "headers-stage_of-loop-path-preserved",
            "headers-traits-check_supertraits-child-requires",
            "headers-traits-check_supertraits-finished_trait-requires",
            "headers-traits-check_supertraits-holds_dyn_of-requires",
            "headers-traits-check_supertraits-loop-bound-preserved",
            "headers-type_definition-assume_for_layout-loop-subject-preserved",
            "headers-type_definition-impl-Variants-a-mark_default-returns-clause-variants",
            "headers-type_definition-impl-Variants-a-push-returns-clause-variants",
            "headers-type_definition-impl-Variants-a-push-returns-in-Unit-clause-variants",
            "headers-type_definition-impl-Variants-a-push_discriminant-returns-clause-has",
            "headers-type_definition-keys_of-loop-path-preserved",
            "headers-type_definition-other_bounds-loop-subject-preserved",
            "headers-type_definition-other_bounds-trait_bound-ty-requires-clause-subject",
            "headers-type_definition-possible_keys-loop-bound-preserved",
            "headers-type_definition-push_field-returns",
            "inferred-arity-are_in_scope-loop-it-preserved",
            "inferred-arity-are_on_parameters-loop-it-preserved",
            "inferred-arity-data_item-unwrap-allowed",
            "inferred-arity-has_its_bounds-loop-bound-preserved",
            "inferred-arity-has_its_markers-loop-rule-preserved",
            "inferred-arity-parameters_of-loop-index-preserved",
            "inferred-default_only-first_missing-loop-trait_id-preserved",
            "inferred-default_only-holds_impl-loop-parameter-preserved",
            "inferred-default_only-holds_impl-matches!head_at-in-Witness-requires",
            "inferred-default_only-spread_default_only-add_one-requires",
            "inferred-default_only-spread_default_only-loop-entry-preserved",
            "inferred-field_types-loop-field-preserved",
            "inferred-field_types-loop-variant-preserved",
            "inferred-ghosts-enter-returns",
            "inferred-ids_at-in_bounds-types",
            "inferred-ids_at-loop-index-preserved",
            "inferred-known-impl-FactTable-a-push-invariant_of-self",
            "inferred-known-impl-FactTable-a-replace-invariant_of-self",
            "inferred-marker-best_rules-loop-lang-preserved",
            "inferred-marker-impl-Walk-a-has_bound-head_at-requires",
            "inferred-marker-impl-Walk-a-has_bound-loop-bound-preserved",
            "inferred-marker-impl-Walk-a-require-returns-clause-conditions",
            "inferred-marker-impl-Walk-a-require_conditions-is_declared-requires-clause-given",
            "inferred-marker-impl-Walk-a-require_conditions-loop-ty-preserved",
            "inferred-marker-impl-Walk-a-require_each_projected-loop-projected-preserved",
            "inferred-marker-impl-Walk-a-require_field-loop-required-preserved",
            "inferred-marker-impl-Walk-a-require_named-in_bounds-arguments",
            "inferred-marker-impl-Walk-a-require_named-loop-index-preserved",
            "inferred-marker-impl-Walk-a-require_parts-returns",
            "inferred-marker-is_simds_own-is_implied-requires",
            "inferred-marker-is_simds_own-loop-declared-preserved",
            "inferred-marker-on_parameters-loop-ty-preserved",
            "inferred-marker-push_condition-returns-then-eq",
            "inferred-marker-rule_so_far-loop-rule-preserved",
            "inferred-marker-rule_so_far-returns-then-eq",
            "inferred-marker-rules_of-loop-rule-preserved",
            "inferred-marker-rules_of-with_fields-requires-clause-before",
            "inferred-marker-settled_rule-loop-rule-preserved",
            "inferred-outlives-each_with_all-loop-item-preserved",
            "inferred-outlives-require_argument-returns",
            "inferred-outlives-require_arguments-loop-bound-preserved",
            "inferred-outlives-require_arguments-require_argument-requires-clause-bound",
            "inferred-outlives-require_built_in-loop-target-preserved",
            "inferred-outlives-require_built_in-require_type-requires-clause-has",
            "inferred-outlives-require_head-loop-longer-preserved",
            "inferred-outlives-require_head-returns-then-matches",
            "inferred-outlives-require_type-loop-walk-preserved",
            "inferred-outlives-required_by-loop-walk-preserved",
            "inferred-outlives-returned_lifetimes-loop-walk-preserved",
            "inferred-outlives-with_functions-loop-item-preserved",
            "inferred-outlives-with_more-loop-bound-preserved",
            "inferred-outlives-without_uncaptured-loop-bound-preserved",
            "inferred-plain-enter_if_plain-returns-2",
            "inferred-push_in_order-loop-stack-preserved",
            "inferred-rounds-start-in_bounds-types",
            "inferred-rounds-start-loop-index-preserved",
            "inferred-rounds-start-start_one-requires-clause-index",
            "inferred-unused-is_in_no_field-loop-field-preserved",
            "inferred-unused-is_in_no_field-push_slots-requires",
            "inferred-unused-push_lifetimes-loop-lifetime-preserved",
            "inferred-unused-push_slots-loop-walk-preserved",
            "inferred-unused-remove_decided-loop-parameter-preserved",
            "inferred-unused-remove_decided-remove_decided_by-requires",
            "inferred-unused-remove_decided_by-loop-part-preserved",
            "inferred-unused-remove_decided_by-loop-slot-preserved",
            "inferred-unused-remove_decided_by-matches!head_at-requires",
            "inferred-unused-remove_decided_by-push_slots-else-matches-requires",
            "inferred-unused-remove_decided_by-push_slots-requires",
            "inferred-with_answers-loop-rule-preserved",
            "interface-markers-assume_all-loop-bound-preserved",
            "interface-push_header_mentions-loop-argument-preserved",
            "interface-push_header_mentions-matches!head_at-requires",
            "interface-push_header_mentions-push_named-then-not-matches-requires",
            "interface-push_mentions-loop-needed-preserved",
            "interface-push_mentions-loop-parameter-preserved",
            "interface-push_mentions-loop-part-preserved",
            "interface-push_mentions-loop-rule-preserved",
            "interface-push_named-loop-walk-preserved",
            "interface-reach-impl-Search-a-add_runs-loop-parent-preserved",
            "interface-reach-push_hidden_impls-loop-part-preserved",
            "macros-bodies-all_calls-loop-body-preserved",
            "macros-impl-Resolver-s-expand_sites-room-preserved",
            "macros-impl-Resolver-s-expand_sites-rounds-preserved",
            "macros-imports-through_blocks-loop-import-preserved",
            "macros-recheck-first_mistaken-loop-found-preserved",
            "names-impl-Names-add_library-invariant_of-shared",
            "names-impl-Names-add_library-loop-key-preserved",
            "names-impl-Names-push_shared_from-loop-key-preserved",
            "names-impl-PublicNames-new-loop-position-preserved",
            "names-index-impl-Index-push_named-invariant_of-self",
            "names-index-impl-Index-push_unnamed-invariant_of-self",
            "names-index-impl-Names-all_from-loop-binding-preserved",
            "names-index-impl-Names-all_from-loop-key-preserved",
            "names-index-put-returns-clause-others",
            "names-index-put-returns-clause-put",
            "names-index-shorten-returns-clause-others",
            "resolver-checks-check_aliases-loop-kind-preserved",
            "resolver-checks-check_aliases-loop-kind-preserved-2",
            "resolver-checks-check_members-loop-id-preserved",
            "resolver-checks-check_members-present-requires",
            "resolver-impl-Resolver-s-check_negative_impls-loop-file-preserved",
            "resolver-interfaces-push_named_bounds-loop-bound-2-preserved",
            "resolver-interfaces-push_named_bounds-loop-bound-preserved",
            "resolver-interfaces-reach-bounds_of-loop-parameter-preserved",
            "resolver-interfaces-reach-bounds_of-loop-part-preserved",
            "resolver-loaded-impl-Definitions-ids_beyond-loop-item-preserved",
            "resolver-loaded-impl-Definitions-load-loop-interface-2-preserved",
            "resolver-loaded-impl-Definitions-load-loop-interface-preserved",
            "resolver-loaded-impl-Definitions-load_names-loop-lang-preserved",
            "resolver-loaded-impl-Inherited-of-loop-interface-preserved",
            "resolver-loaded-impl-Loaded-with_parts-loop-interface-preserved",
            "resolver-locations_of-loop-index-preserved",
            "resolver-of_kind-loop-kind-preserved",
            "resolver-outlines-any_waits-loop-kind-preserved",
            "resolver-outlines-functions_among-loop-index-preserved",
            "resolver-outlines-impl-Resolver-s-end_turn-returns-clause-done",
            "resolver-outlines-impl-Resolver-s-end_turn-take_outline-requires-clause-id",
            "resolver-outlines-impl-Resolver-s-end_turns-end_turn-requires-clause-turn",
            "resolver-outlines-impl-Resolver-s-try_outlines-returns-clause-stuck",
            "resolver-outlines-pending-loop-position-preserved-2",
            "resolver-outlines-take_defined-loop-entry-preserved",
            "resolver-privacy-chosen-loop-part-preserved",
            "resolver-rings-add_mentions-loop-walk-preserved",
            "resolver-rings-mentions-loop-field-preserved",
            "resolver-stages-impl-Resolver-s-note_impl-returns",
            "resolver-stages-impl-Resolver-s-report_endless-loop-entry-preserved",
            "resolver-storing-impl-Resolver-s-add_and_replace-loop-batch-preserved",
            "resolver-storing-impl-Resolver-s-add_and_replace-replace_each-requires-clause-items",
            "resolver-storing-impl-Resolver-s-locate-returns-clause-keeps",
            "resolver-storing-impl-Resolver-s-replace_each-loop-item-preserved",
            "resolver-storing-impl-Resolver-s-replace_each-present-requires",
            "resolver-storing-impl-Resolver-s-replace_each-put-requires-clause-joins",
            "resolver-storing-impl-Resolver-s-replace_each-put-requires-clause-sort",
            "resolver-traits_where-loop-kind-preserved",
            "resolver-variables-impl-Text-add_hiders-loop-name-preserved",
            "resolver-waiting-impl-Waiting-take_woken-loop-self-preserved",
            "scope-binders-arrows_up_to-loop-it-preserved",
            "scope-binders-declared_up_to-loop-index-preserved",
            "scope-binders-impl-Binders-a-declare_at-invariant_of-self",
            "scope-binders-impl-Binders-a-find-loop-it-preserved",
            "scope-binders-impl-Binders-a-find-returns-then-eq",
            "scope-binders-impl-Binders-a-mention-invariant_of-self",
            "scope-binders-impl-Binders-a-only_input-loop-it-preserved",
            "scope-binders-impl-Binders-a-only_input-overflow_sub-only",
            "scope-binders-impl-Binders-a-start_arrow-invariant_of-self",
            "scope-binders-mentions_up_to-loop-it-preserved",
            "scope-bound-dyn_type-has_head-head-requires",
            "scope-bound-dyn_type-has_head-loop-bound-preserved",
            "scope-bound-dyn_type-impl-Scope-a-dyn_type-loop-trait_id-preserved",
            "scope-bound-dyn_type-impl-Scope-a-implicit_in_dyn-is_callable-requires",
            "scope-bound-dyn_type-impl-Scope-a-implicit_in_dyn-loop-bound-preserved",
            "scope-bound-dyn_type-impl-Scope-a-in_dyn_order-loop-bound-preserved",
            "scope-bound-dyn_type-impl-Scope-a-in_dyn_order-rank_in_dyn-requires",
            "scope-bound-dyn_type-impl-Scope-a-misplaces_unconditional-is_callable-requires",
            "scope-bound-dyn_type-impl-Scope-a-misplaces_unconditional-loop-bound-preserved",
            "scope-bound-dyn_type-impl-Scope-a-misplaces_unconditional-present-requires",
            "scope-bound-dyn_type-impl-Scope-a-misplaces_unconditional-present_trait-requires",
            "scope-bound-has_rival-are_rivals-requires",
            "scope-bound-has_rival-loop-other-preserved",
            "scope-bound-impl-Scope-a-assume_bound-invariant_of-self",
            "scope-bound-impl-Scope-a-fix_in_open-child-requires",
            "scope-bound-impl-Scope-a-fix_in_open-fix_in_finished-requires-clause-is_trait",
            "scope-bound-impl-Scope-a-fix_in_open-matches!head-requires",
            "scope-bound-nested-impl-Scope-a-check_own_types-loop-path-preserved",
            "scope-bound-nested-impl-Scope-a-declare_own_types-loop-subject-preserved",
            "scope-bound-nested-impl-Scope-a-declare_own_types-own_projections-own-requires-clause-subject",
            "scope-bound-nested-impl-Scope-a-declare_projections-loop-path-preserved",
            "scope-bound-nested-impl-Scope-a-with_own_types-loop-path-preserved",
            "scope-bound-push_unless_rival-returns",
            "scope-bound-sharing-binds_family_argument-add_bound_lifetimes-requires",
            "scope-bound-sharing-binds_family_argument-add_bound_lifetimes-then-not-matches-requires",
            "scope-bound-sharing-binds_family_argument-loop-argument-preserved",
            "scope-bound-sharing-depends_on_bound-head-requires",
            "scope-bound-sharing-depends_on_bound-loop-child-preserved",
            "scope-bound-sharing-depends_on_bound-loop-lifetime-preserved",
            "scope-bound-sharing-depends_on_bound-loop-walk-preserved",
            "scope-bound-sharing-fixed-impl-Scope-a-bound_on_fixed-new-bound-requires",
            "scope-bound-sharing-fixed-impl-Scope-a-carried_earlier-carried_under-requires-clause-root",
            "scope-bound-sharing-fixed-impl-Scope-a-carried_earlier-loop-fact-preserved",
            "scope-bound-sharing-fixed-impl-Scope-a-carried_under-carried_by-requires-clause-fact",
            "scope-bound-sharing-fixed-impl-Scope-a-carried_under-loop-fact-preserved",
            "scope-bound-sharing-impl-Scope-a-push_shared-returns-clause-has",
            "scope-bound-sharing-impl-Scope-a-push_shared_witness-returns-clause-has",
            "scope-bound-sharing-impl-Scope-a-sharing_facts-loop-fact-preserved",
            "scope-bound-sharing-impl-Scope-a-sharing_facts-may_share-requires-clause-bound",
            "scope-bound-sharing-impl-Scope-a-witness_bindings-loop-self-preserved-2",
            "scope-bound-sharing-nest-loop-position-preserved",
            "scope-bound-sharing-order-impl-Scope-a-put_families_first-loop-subject-preserved",
            "scope-bound-sharing-order-impl-Scope-a-rank_among-loop-other-preserved",
            "scope-bound-sharing-order-impl-Scope-a-take_followers-are_known_to_differ-requires-clause-a",
            "scope-bound-sharing-order-impl-Scope-a-take_followers-are_known_to_differ-requires-clause-b",
            "scope-bound-sharing-order-impl-Scope-a-take_followers-loop-name-preserved",
            "scope-bound-sharing-order-impl-Scope-a-take_followers-loop-other-preserved",
            "scope-bound-sharing-order-impl-Scope-a-take_followers-loop-subject-2-preserved",
            "scope-bound-sharing-order-impl-Scope-a-take_followers-loop-subject-preserved",
            "scope-bound-sharing-order-impl-Scope-a-take_followers-may_be_same_subject-requires-clause-a",
            "scope-bound-sharing-order-impl-Scope-a-take_followers-may_be_same_subject-requires-clause-b",
            "scope-bound_of-impl-Scope-a-assumed_bound-are_same-requires",
            "scope-bound_of-impl-Scope-a-assumed_bound-loop-fact-preserved",
            "scope-bound_of-impl-Scope-a-assumed_bound-returns-then-are_same",
            "scope-capture-any_names_level-loop-ty-preserved",
            "scope-capture-any_names_level-names_level-requires",
            "scope-capture-bindings_of-loop-walk-preserved",
            "scope-capture-has_stray-loop-index-preserved",
            "scope-capture-impl-Captured-arguments-loop-index-preserved",
            "scope-capture-impl-Captured-decides-loop-walk-preserved",
            "scope-capture-impl-Captured-decides_lifetimes-loop-walk-preserved-2",
            "scope-capture-impl-Captured-has_arguments_of-decides-requires",
            "scope-capture-impl-Captured-has_arguments_of-loop-argument-preserved",
            "scope-capture-impl-Captured-has_arguments_of-matches!head_at-requires",
            "scope-capture-impl-Captured-over-loop-index-preserved",
            "scope-capture-impl-Captured-set-returns",
            "scope-capture-impl-Captured-term-returns-then-own-index",
            "scope-capture-names_any-loop-argument-preserved",
            "scope-capture-names_any-names_lifetime_or_level-requires",
            "scope-capture-written_method-loop-index-preserved",
            "scope-family-are_rivals-are_all_same-requires-clause-a",
            "scope-family-are_rivals-are_all_same-requires-clause-b",
            "scope-family-check_binding-add_bound_lifetimes-requires",
            "scope-family-check_binding-loop-argument-preserved",
            "scope-family-check_binding-loop-lifetime-2-preserved",
            "scope-family-check_binding-loop-lifetime-preserved",
            "scope-family-has_same-are_identical-requires-clause-left",
            "scope-family-has_same-loop-other-preserved",
            "scope-family-impl-Scope-a-assume_if_static-invariant_of-self",
            "scope-family-impl-Scope-a-check_binder-add_bound_lifetimes-2-requires",
            "scope-family-impl-Scope-a-check_binder-add_bound_lifetimes-requires",
            "scope-family-impl-Scope-a-check_binder-check_binding-requires",
            "scope-family-impl-Scope-a-check_binder-loop-argument-preserved",
            "scope-family-impl-Scope-a-check_binder-loop-child-preserved",
            "scope-family-impl-Scope-a-exact_fact-has_same-requires-clause-has",
            "scope-family-impl-Scope-a-exact_fact-loop-wanted-preserved",
            "scope-family-impl-Scope-a-follows_from-is_same_bound-requires-clause-a",
            "scope-family-impl-Scope-a-follows_from-loop-fact-preserved",
            "scope-family-impl-Scope-a-may_name_family-has_family-requires",
            "scope-family-impl-Scope-a-may_name_family-loop-fact-preserved",
            "scope-family-mentions_first-loop-walk-preserved",
            "scope-generics-copied-impl-Scope-a-copy_generics-copy_outlives-requires-clause-declared",
            "scope-generics-copied-impl-Scope-a-copy_generics-loop-outlives-preserved",
            "scope-generics-copied-impl-Scope-a-copy_outlives-invariant_of-self",
            "scope-generics-copied-impl-Scope-a-copy_parameter-unreachable!abort-allowed",
            "scope-generics-export-impl-Scope-a-export_defaults-intern-requires",
            "scope-generics-export-impl-Scope-a-export_defaults-loop-index-preserved",
            "scope-generics-export-impl-Scope-a-export_goals-intern-requires",
            "scope-generics-export-impl-Scope-a-export_goals-loop-goal-preserved",
            "scope-generics-export-impl-Scope-a-export_outlives-intern-requires",
            "scope-generics-export-impl-Scope-a-export_outlives-loop-entry-preserved",
            "scope-generics-export-impl-Scope-a-export_parameter-returns-clause-has",
            "scope-generics-export-impl-Scope-a-export_parameter-returns-clause-names",
            "scope-generics-export-impl-Scope-a-export_with-loop-name-preserved",
            "scope-generics-from_trait-impl-Scope-a-assume_borrows-child-target-requires",
            "scope-generics-from_trait-impl-Scope-a-assume_borrows-head-requires",
            "scope-generics-from_trait-impl-Scope-a-assume_borrows-lifetimes-requires",
            "scope-generics-from_trait-impl-Scope-a-assume_borrows-loop-input-preserved",
            "scope-generics-from_trait-impl-Scope-a-assume_from_trait-find_written-requires-clause-subject",
            "scope-generics-from_trait-impl-Scope-a-assume_from_trait-loop-subject-preserved",
            "scope-generics-from_trait-impl-Scope-a-has_same_bounds-are_same-requires",
            "scope-generics-from_trait-impl-Scope-a-is_clone_of_copy-loop-index-preserved",
            "scope-generics-from_trait-impl-Scope-a-is_implicit-loop-index-preserved",
            "scope-generics-impl-Scope-a-add_default-invariant_of-self",
            "scope-generics-impl-Scope-a-assume_in_order-assume_in_rounds-else-assume_in_rounds-requires-clause-pending",
            "scope-generics-impl-Scope-a-assume_in_rounds-assume_outermost-requires-clause-subject",
            "scope-generics-impl-Scope-a-assume_in_rounds-loop-subject-preserved",
            "scope-generics-impl-Scope-a-assume_outlives-loop-index-preserved",
            "scope-generics-inherited-impl-Scope-a-inherit-inherit_outlives-requires-clause-declared",
            "scope-generics-inherited-impl-Scope-a-inherit-loop-name-preserved",
            "scope-generics-inherited-impl-Scope-a-inherit-loop-outlives-preserved",
            "scope-generics-inherited-impl-Scope-a-inherit_outlives-invariant_of-self",
            "scope-generics-inherited-impl-Scope-a-inherit_outlives-invariant_of-self-2",
            "scope-generics-inherited-impl-Scope-a-inherit_parameter-invariant_of-self",
            "scope-generics-needed-impl-Scope-a-assume_needs-copy_type-ty-requires-clause-declared",
            "scope-generics-needed-impl-Scope-a-assume_needs-loop-bound-preserved",
            "scope-generics-needed-impl-Scope-a-assume_outliving-loop-longer-preserved",
            "scope-generics-needed-impl-Scope-a-assume_outliving-loop-walk-preserved",
            "scope-generics-needed-impl-Scope-a-has_outlives-loop-known-preserved",
            "scope-generics-needed-needing_among-loop-walk-preserved",
            "scope-generics-needed-with_needed_bounds-with_more_outlives-requires",
            "scope-generics-push_all-returns",
            "scope-generics-push_bound-returns",
            "scope-identity-loop-index-2-preserved",
            "scope-impl-Scope-a-add_parameter-invariant_of-self",
            "scope-impl-Scope-a-add_witness-invariant_of-self",
            "scope-impl-Scope-a-assume-invariant_of-self",
            "scope-impl-Scope-a-fact_of_parameter-head-requires",
            "scope-impl-Scope-a-fact_of_parameter-loop-fact-preserved",
            "scope-impl-Scope-a-fact_of_parameter-returns-then-eq",
            "scope-impl-Scope-a-push_fact-invariant_of-self",
            "scope-impl-Scope-a-take_goals-returns-clause-goals",
            "scope-impl_trait-copy_all-loop-it-preserved",
            "scope-impl_trait-impl-Scope-a-add_returned-invariant_of-self",
            "scope-impl_trait-impl-Scope-a-declare_unnamed-invariant_of-self",
            "scope-impl_trait-impl-Scope-a-impl_type-loop-it-preserved",
            "scope-impl_trait-impl-Scope-a-impl_type-returns-then-eq",
            "scope-impl_trait-impl-Scope-a-name_after-loop-earlier-preserved",
            "scope-impl_trait-impl-Scope-a-type_parameter-loop-it-preserved",
            "scope-implicit-impl-Scope-assume_drop_under-child-requires",
            "scope-implicit-impl-Scope-assume_drop_under-holds_for_all-requires",
            "scope-implicit-impl-Scope-assume_drop_under-loop-fact-preserved",
            "scope-implicit-impl-Scope-assume_drops-assume_drop_under-requires-clause-has",
            "scope-implicit-impl-Scope-assume_drops-loop-index-preserved",
            "scope-implicit-impl-Scope-assume_drops-loop-ty-preserved",
            "scope-implicit-impl-Scope-assume_drops_in_parts-loop-fact-preserved",
            "scope-implicit-impl-Scope-assume_drops_in_parts-matches!child-then-requires",
            "scope-implicit-impl-Scope-assume_drops_in_parts-matches!head-requires",
            "scope-implicit-impl-Scope-assume_drops_in_parts-push_open_types-requires-clause-written",
            "scope-implicit-impl-Scope-assume_missing_drops-for_all-bound-requires",
            "scope-implicit-impl-Scope-assume_missing_drops-loop-ty-preserved",
            "scope-implicit-impl-Scope-assume_open_drops-child-requires",
            "scope-implicit-impl-Scope-assume_open_drops-loop-fact-preserved",
            "scope-implicit-impl-Scope-assume_open_drops-matches!head-requires",
            "scope-implicit-impl-Scope-assume_open_drops-push_open_types-requires-clause-written",
            "scope-implicit-impl-Scope-assume_pointers_unconditional-head-requires",
            "scope-implicit-impl-Scope-assume_pointers_unconditional-intern-requires",
            "scope-implicit-impl-Scope-assume_pointers_unconditional-loop-fact-preserved",
            "scope-implicit-impl-Scope-assume_pointers_unconditional-loop-pointer-preserved",
            "scope-implicit-impl-Scope-assume_pointers_unconditional-new-marker-requires",
            "scope-implicit-impl-Scope-is_bounded_by-child-requires",
            "scope-implicit-impl-Scope-is_bounded_by-implies-requires-clause-given",
            "scope-implicit-impl-Scope-is_bounded_by-loop-fact-preserved",
            "scope-implicit-impl-Scope-push_open_types-loop-fact-preserved",
            "scope-implicit-impl-Scope-push_open_types-may_leave_open-requires",
            "scope-implicit-impl-Scope-push_open_types-push_types_of-requires-clause-fact",
            "scope-implicit-impl-Scope-push_open_types-root_of-requires",
            "scope-implicit-impl-Scope-push_types_at-loop-index-preserved",
            "scope-implicit-pointers_in-loop-walk-preserved-2",
            "scope-level-impl-Scope-a-is_at_any_levels-loop-walk-preserved",
            "scope-lifetime-has_one_only_in_result-add_bound_lifetimes-requires",
            "scope-lifetime-has_one_only_in_result-loop-input-preserved",
            "scope-lifetime-has_one_only_in_result-loop-lifetime-preserved",
            "scope-lifetime-impl-Scope-a-after_input-next_input-requires-clause-arrow",
            "scope-named_impl-add_name-returns",
            "scope-named_impl-arguments-impl-Scope-a-check_independent-loop-implemented-preserved",
            "scope-named_impl-arguments-impl-Scope-a-complete_arguments-loop-it-preserved",
            "scope-named_impl-arguments-impl-Scope-a-name_for-loop-argument-preserved",
            "scope-named_impl-arguments-impl-Scope-a-name_for-namesake_for-requires-clause-name",
            "scope-named_impl-arguments-impl-Scope-a-name_for-returns-in-Some",
            "scope-named_impl-arguments-impl-Scope-a-next_written-returns-clause-has",
            "scope-named_impl-arguments-impl-Scope-a-push_until_name-loop-index-preserved",
            "scope-named_impl-arguments-impl-Scope-a-push_witnesses-loop-self-preserved",
            "scope-named_impl-holds_witness-loop-walk-preserved",
            "scope-named_impl-impl-Scope-a-fact_with_member-loop-id-preserved",
            "scope-named_impl-impl-Scope-a-set_own_name-loop-index-preserved",
            "scope-named_impl-impl-Scope-a-sole_impl-loop-id-preserved",
            "scope-named_impl-impl-Scope-a-sole_impl-loop-id-preserved-2",
            "scope-named_impl-impl-Scope-a-term_of_name-loop-inner-preserved",
            "scope-named_impl-impl-Scope-a-term_of_name-loop-inner-preserved-2",
            "scope-named_impl-impl-Scope-a-trait_of_own_impl-head-requires",
            "scope-named_impl-impl-Scope-a-trait_of_own_impl-loop-fact-preserved",
            "scope-object-binder_of-add_bound_lifetimes-requires",
            "scope-object-binder_of-loop-child-preserved",
            "scope-object-binder_of-loop-lifetime-preserved",
            "scope-object-impl-Scope-add_dyn_bound-list_in_dyn-requires-clause-fact",
            "scope-object-impl-Scope-add_dyn_bound-loop-fact-preserved",
            "scope-object-impl-Scope-add_dyn_bound-loop-fact-preserved-2",
            "scope-object-impl-Scope-list_in_dyn-returns-clause-listed",
            "scope-object-is_among-are_identical-requires-clause-left",
            "scope-object-is_among-are_same-requires",
            "scope-object-is_among-loop-other-preserved",
            "scope-path-arguments-default_of-loop-index-preserved",
            "scope-path-arguments-default_of-returns-then-index-parameter",
            "scope-path-forms-impl-Scope-a-assumes_within-child-requires",
            "scope-path-forms-impl-Scope-a-assumes_within-implies_form-requires",
            "scope-path-forms-impl-Scope-a-assumes_within-loop-fact-preserved",
            "scope-path-forms-impl-Scope-a-assumes_within-matches!head-requires",
            "scope-path-forms-impl-Scope-a-implies_form-loop-form-preserved",
            "scope-path-impl-Scope-a-tie_lifetimes-loop-lifetime-preserved",
            "scope-projection-binding_in-head_at-requires",
            "scope-projection-binding_in-loop-child-preserved",
            "scope-projection-binding_in-returns-then-eq",
            "scope-projection-next_lifetimes-add_bound_lifetimes-requires",
            "scope-projection-next_lifetimes-loop-argument-preserved",
            "scope-reduce-has_rival-are_same-requires",
            "scope-reduce-has_rival-is_same_bound-requires-clause-a",
            "scope-reduce-has_rival-loop-other-preserved",
            "scope-reduce-impl-Scope-a-reduce-loop-walk-preserved",
            "scope-reduce-impl-Scope-check_within-loop-walk-preserved",
            "scope-reduce-replaced-rebuilt-requires-clause-children",
            "scope-returned-fixes-head-requires",
            "scope-returned-fixes-loop-part-preserved",
            "scope-returned-fixes_a_family-head-requires",
            "scope-returned-fixes_a_family-loop-part-preserved",
            "scope-returned-gathering-declare_bound-apply-requires",
            "scope-returned-gathering-declare_bound-loop-part-preserved",
            "scope-returned-gathering-impl-Scope-a-merge_promise-returns",
            "scope-returned-gathering-impl-Scope-a-merge_promise-returns-else-position_of",
            "scope-returned-gathering-impl-Scope-a-promises-add_promise-in-Some-2-requires-clause-all",
            "scope-returned-gathering-impl-Scope-a-promises-is_on-requires",
            "scope-returned-gathering-impl-Scope-a-promises-loop-bound-preserved",
            "scope-returned-gathering-impl-Scope-a-promises-returns-clause-has",
            "scope-returned-gathering-impl-Scope-a-promises-without_binder-promise-requires-clause-bound",
            "scope-returned-gathering-names_once-loop-part-preserved",
            "scope-returned-gathering-names_once-mentions-requires",
            "scope-returned-gathering-promises_all_of-has_same-requires-clause-has",
            "scope-returned-gathering-promises_all_of-loop-part-preserved",
            "scope-returned-impl-Scope-a-add_bounds_on_parts-add_parts_of-requires-clause-fact",
            "scope-returned-impl-Scope-a-add_bounds_on_parts-loop-promise-preserved",
            "scope-returned-impl-Scope-a-add_bounds_on_parts-with_inherited-whole-requires-clause-bound",
            "scope-returned-impl-Scope-a-add_parts_of-loop-index-preserved",
            "scope-returned-impl-Scope-a-close_all-closed_bound-bound-requires-clause-promise",
            "scope-returned-impl-Scope-a-close_all-loop-promise-preserved",
            "scope-returned-impl-Scope-a-is_in_a_bound-is_on_returned-requires",
            "scope-returned-impl-Scope-a-is_in_a_bound-loop-fact-preserved",
            "scope-returned-impl-Scope-a-is_in_a_bound-loop-promise-preserved",
            "scope-returned-impl-Scope-a-is_in_a_bound-mentions-requires",
            "scope-returned-impl-Scope-a-is_in_a_bound-mentions-then-not-is_on_returned-requires",
            "scope-returned-impl-Scope-a-keep-head-requires",
            "scope-returned-impl-Scope-a-keep-loop-part-preserved",
            "scope-returned-impl-Scope-a-keep_captured-loop-lifetime-preserved",
            "scope-returned-impl-Scope-a-push_trait_bound-returns-clause-all",
            "scope-returned-impl-Scope-a-require_promised-loop-bound-preserved",
            "scope-returned-impl-Scope-a-require_promised-require-requires-clause-bound",
            "scope-returned-impl-Scope-a-take_unconditional-returns",
            "scope-returned-impl-Scope-a-with_inherited-loop-part-preserved",
            "scope-returned-impl-Scope-a-with_inherited-make-requires",
            "scope-returned-impl-Scope-a-with_inherited-matches!head-requires",
            "scope-returned-mark_first-returns",
            "scope-returned-mentions-loop-walk-init",
            "scope-returned-mentions-loop-walk-preserved",
            "scope-returned-promised-only_lifetime-loop-lifetime-preserved",
            "scope-returned-promised-record_promised-returns",
            "scope-returned-take_bindings-returns-clause-bindings",
            "scope-search-assumed-impl-Scope-a-after_supertrait-choose_assumed-requires-clause-about",
            "scope-search-assumed-impl-Scope-a-choose_assumed-has_lifetimes_of-requires",
            "scope-search-assumed-impl-Scope-a-choose_assumed-is_same_bound-requires-clause-a",
            "scope-search-assumed-impl-Scope-a-choose_assumed-loop-fact-preserved",
            "scope-search-assumed-impl-Scope-a-choose_assumed-returns-then-has_lifetimes_of-clause-has",
            "scope-search-assumed-impl-Scope-a-facts_toward-loop-self-preserved",
            "scope-search-assumed-impl-Scope-a-first_subject-child-copy-requires",
            "scope-search-assumed-impl-Scope-a-first_subject-loop-earlier-preserved",
            "scope-search-assumed-impl-Scope-a-gather-loop-self-preserved",
            "scope-search-assumed-impl-Scope-a-gather-returns-in_err-part_count-clause-about",
            "scope-search-assumed-impl-Scope-a-push_parts-loop-index-preserved",
            "scope-search-assumed-impl-Scope-a-push_supertraits-loop-about-preserved",
            "scope-search-by_impl-impl-Scope-a-after_condition-next_condition-requires-clause-rule",
            "scope-search-by_impl-impl-Scope-a-after_content-next_content-requires-clause-contents",
            "scope-search-by_rule-lists-loop-bound-preserved",
            "scope-search-by_rule-lists-matches!head-requires",
            "scope-search-by_rule-takes-are_all_same-requires-clause-a",
            "scope-search-impl-Scope-a-is_own_blanket-are_same-requires",
            "scope-search-impl-Scope-a-is_own_blanket-loop-fact-preserved",
            "scope-sizes-impl-Scope-a-local_trait_of_self-head-requires",
            "scope-sizes-impl-Scope-a-local_trait_of_self-loop-bound-preserved",
            "scope-sizes-impl-Scope-a-own_lang_trait-loop-fact-preserved",
            "scope-sizes-impl-Scope-a-own_lang_trait-matches!head-requires",
            "scope-sizes-impl-Scope-a-without_size_bounds-loop-subject-2-preserved",
            "scope-sizes-impl-Scope-a-without_size_bounds-loop-subject-preserved",
            "scope-sizes-impl-Scope-a-without_size_bounds-take_size_bound-requires-clause-subject",
            "scope-sizes-impl-Scope-a-without_size_bounds-take_size_bound-then-matches-requires-clause-subject",
            "scope-twins-impl-Scope-a-declare_arguments-loop-name-preserved",
            "scope-twins-impl-Scope-a-declare_dyn_bound-loop-name-preserved",
            "scope-twins-impl-Scope-a-list_lang-returns-clause-listed",
            "scope-twins-impl-Scope-a-listed_type-fixed_parts-fixed-requires",
            "scope-twins-impl-Scope-a-listed_type-loop-bound-preserved",
            "scope-twins-impl-Scope-a-listed_type-matches!head-requires",
            "scope-twins-impl-Scope-a-listed_type-part_named-requires",
            "scope-twins-impl-Scope-a-open_names-loop-fact-preserved",
            "scope-twins-impl-Scope-a-open_names-push_open_names-requires",
            "scope-twins-impl-Scope-a-push_twins-loop-bound-preserved",
            "scope-twins-impl-Scope-a-push_twins-twin_bound-requires-clause-bound",
            "scope-ty-after_field-next_field-requires",
            "scope-ty-impl-Scope-a-start_type-returns-clause-next",
            "scope-witness-fixed_parts-children-then-eq-requires",
            "scope-witness-fixed_parts-head-requires",
            "scope-witness-fixed_parts-loop-part-preserved",
            "scope-witness-fixed_witness-loop-value-preserved",
            "scope-witness-fixed_witness-matches!head-requires",
            "scope-witness-fixed_witness-returns-then-not-matches",
            "scope-witness-has_arguments-loop-ty-preserved",
            "scope-witness-has_arguments-matches!head-requires",
            "scope-witness-impl-Scope-a-facts_where-loop-fact-preserved",
            "scope-witness-impl-Scope-a-facts_where-matches!head-requires",
            "scope-witness-impl-Scope-a-normalize_after-normalize_head-requires-clause-inner",
            "scope-witness-impl-Scope-a-push_goal-invariant_of-self",
            "scope-witness-impl-Scope-a-with_supertrait_impls-with_own_impl-requires-clause-inner",
            "scope-witness-is_generic-loop-argument-preserved",
            "scope-witness-is_generic-mentions_first-requires",
            "scope-written-impl-Scope-a-go_on-returns-clause-next",
            "scope-written-impl-Scope-a-resolve_named-loop-parameter-preserved",
            "scope-written-impl-Scope-a-resume_written-returns-clause-next",
            "scope-written-impl-Scope-a-start_written-returns-clause-next",
            "ssa-note_writer-with_block-writers-requires",
            "ssa-rename-impl-Renamer-fresh_name-set_name-requires",
            "ssa-rename-impl-Renamer-rename_move-set_name-requires",
            "steps-contents-push_contents-requires-clause-defined",
            "steps-derive-assume_each-own_type-subject-requires-clause-ty",
            "steps-derive-assume_needs-own_type-subject-requires-clause-ty",
            "steps-derive-derive_by_parameters-loop-index-preserved",
            "steps-derive-has_part-loop-walk-preserved",
            "steps-derive-impl-Definitions-add_inherited_by-add_beside-requires",
            "steps-derive-impl-Definitions-add_inherited_by-loop-method-preserved",
            "steps-derive-projects-has_part-requires",
            "steps-derive-projects-loop-argument-preserved",
            "steps-derive-projects-matches!head_at-requires",
            "steps-derive-push_asked-returns",
            "steps-derive-push_open_parts-loop-walk-preserved",
            "steps-derive-push_projections-loop-index-preserved",
            "steps-derive-type_parameters-loop-index-preserved",
            "steps-derive-unwritten_impl_at-loop-id-preserved",
            "steps-derive-unwritten_methods-loop-id-preserved",
            "steps-derive-without_witnesses-returns",
            "steps-future_drops-loop-location-preserved",
            "steps-impl-Batch-s-push_at-returns",
            "steps-push_markers-derive_marker-requires-clause-subjects",
            "steps-push_markers-loop-rule-preserved",
            "steps-tidying-sweep_last-returns",
            "terms-add_item-returns",
            "terms-binders-add_through_goals-loop-lifetime-preserved",
            "terms-binders-names_outer_binder-loop-lifetime-preserved",
            "terms-comparing-are_all_same-are_same-requires",
            "terms-extend_from-loop-index-preserved",
            "terms-has_plain_arguments-loop-argument-preserved",
            "terms-has_plain_arguments-loop-lifetime-preserved",
            "terms-impl-Arguments-apply_at-apply_to_head-copy-requires-clause-parts",
            "terms-impl-Arguments-apply_to_head-loop-lifetime-preserved",
            "terms-impl-Arguments-apply_to_head-loop-named-preserved",
            "terms-impl-Arguments-apply_to_trait-apply-requires-clause-declared",
            "terms-impl-Arguments-apply_to_trait-loop-part-preserved",
            "terms-impl-Arguments-apply_to_trait-matches!head_at-requires",
            "terms-impl-Arguments-of_trait-returns-clause-has",
            "terms-impl-Arguments-push-returns",
            "terms-intern-add_with_levels-copy-requires",
            "terms-intern_bound-intern-requires",
            "terms-intern_bound-loop-part-preserved",
            "terms-names_level-loop-walk-preserved-2",
            "terms-names_lifetime-loop-lifetime-preserved",
            "terms-names_lifetime-loop-walk-preserved-2",
            "terms-rebinding-impl-Rebinding-apply-remake-copy-requires",
            "terms-trait_arguments-returns",
            "terms-without_keys-loop-ty-preserved",
            "update-changes-push_trait_arguments-loop-argument-preserved",
            "update-changes-push_trait_arguments-push_named_behind-requires",
            "update-dependencies-different_items-loop-item-2-preserved",
            "update-dependencies-different_items-loop-item-preserved",
            "update-dependencies-update_binding-loop-interface-preserved",
            "update-difference-may_have_new_cycle-loop-old-preserved",
            "update-file-is_subsequence-loop-module-preserved",
            "update-impl-Contents-s-function_order-loop-entry-preserved",
            "update-impl-Edit-s-plan-loop-id-preserved",
            "update-impl-Edit-s-plan-loop-id-preserved-2",
            "values-known-product-overflow_mul-result",
            "walk-arith-on_registers-bounded-requires",
            "walk-arith-shifted_held-plain-else-eq-requires",
            "walk-deciding-matches-chained-plain-requires",
            "walk-deciding-matches-of_tests-returns",
            "walk-divide-signed_by_constant-bin-requires",
            "walk-divide-signed_by_constant-bin-whole-requires",
            "walk-lanes-widths-products-of_extended-step_both-requires",
            "walk-memory-address-fold_once-regroup_base-next-requires",
            "walk-rewrite_move-bind_moved-requires",
        ];
        NAMES.binary_search(&name).is_ok()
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
            name: name.to_owned(),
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
