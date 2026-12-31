// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Opt-in rows on the calls of tactics, from what AnTT keeps for its own report in every
//! run (`tactic_calls`, s7 §7.1): in each declaration of 10,000 steps or more the five
//! dearest calls, their steps, and whether they gave the term. No step is counted for this.
//!
//! The steps of two calls never overlap, so those of a family and its `rest` add up to the
//! family's. The microseconds do too, but a call's are an estimate: its declaration's
//! measured time, split by steps.

use std::collections::BTreeMap;
use std::io::Write;

use antt_elab::session::DeclReport;

use super::label;

/// The families whose declarations are proofs that call tactics.
const FAMILIES: [&str; 2] = ["answers", "proofs"];
const DEAREST: usize = 30;

#[derive(Default)]
struct Part {
    count: u64,
    steps: u64,
    micros: u64,
}

impl Part {
    fn add(&mut self, steps: u64, micros: u64) {
        self.count = self.count.saturating_add(1);
        self.steps = self.steps.saturating_add(steps);
        self.micros = self.micros.saturating_add(micros);
    }
}

struct Declaration<'a> {
    family: &'static str,
    module: &'a str,
    report: &'a DeclReport,
}

impl Declaration<'_> {
    fn micros(&self) -> u64 {
        let counters = &self.report.counters;
        counters.elab_micros.saturating_add(counters.kernel_micros)
    }
}

#[derive(Default)]
pub(super) struct Calls<'a> {
    // By family, tactic and whether the call gave the term.
    kept: BTreeMap<(&'static str, &'a str, bool), Part>,
    // What no kept call has. Each declaration counts here once.
    rest: BTreeMap<&'static str, Part>,
    dearest: Vec<Declaration<'a>>,
}

impl<'a> Calls<'a> {
    pub(super) fn add(&mut self, family: &'static str, module: &'a str, report: &'a DeclReport) {
        let elab = report.counters.elab_micros;
        // A reused report has the steps of the run that made it.
        let steps = if report.reused {
            0
        } else {
            report.steps.elaboration
        };
        if FAMILIES.contains(&family) {
            let (mut other, mut micros) = (steps, elab);
            for call in report.spent.iter().flat_map(|it| &it.tactic_calls) {
                let of_call = call.steps.min(other);
                if of_call == 0 {
                    continue;
                }
                let part = u128::from(elab) * u128::from(of_call) / u128::from(steps);
                let part = u64::try_from(part).unwrap_or(u64::MAX).min(micros);
                other -= of_call;
                micros -= part;
                let key = (family, call.tactic.as_str(), call.gave_the_term);
                self.kept.entry(key).or_default().add(of_call, part);
            }
            self.rest.entry(family).or_default().add(other, micros);
        }
        let new = Declaration {
            family,
            module,
            report,
        };
        if report.reused || new.micros() == 0 {
            return;
        }
        let i = self
            .dearest
            .partition_point(|it| it.micros() >= new.micros());
        if i < DEAREST {
            self.dearest.truncate(DEAREST - 1);
            self.dearest.insert(i, new);
        }
    }

    /// The last row has the number of those before it, so that a reader sees if one is missing.
    pub(super) fn write(&self, out: &mut dyn Write, pid: u32) -> std::io::Result<()> {
        writeln!(out, "proof-tactic-v1 {pid} begin")?;
        for (&(family, tactic, gave), it) in &self.kept {
            let how = if gave { "gave" } else { "failed" };
            writeln!(
                out,
                "proof-tactic-v1 {pid} {how} {family} {} {} {} {}",
                label(tactic),
                it.count,
                it.steps,
                it.micros
            )?;
        }
        for (family, it) in &self.rest {
            writeln!(
                out,
                "proof-tactic-v1 {pid} rest {family} - {} {} {}",
                it.count, it.steps, it.micros
            )?;
        }
        for it in &self.dearest {
            let (mut failed, mut steps) = (0u64, 0u64);
            for call in it.report.spent.iter().flat_map(|it| &it.tactic_calls) {
                if !call.gave_the_term {
                    failed += 1;
                    steps = steps.saturating_add(call.steps);
                }
            }
            writeln!(
                out,
                "proof-tactic-v1 {pid} declaration {} {} {} {} {failed} {steps} {} {}",
                it.family,
                it.report.counters.elab_micros,
                it.report.counters.kernel_micros,
                it.report.steps.elaboration,
                label(it.module),
                label(&it.report.name)
            )?;
        }
        let rows = self.kept.len() + self.rest.len() + self.dearest.len();
        writeln!(out, "proof-tactic-v1 {pid} end {rows}")
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use antt_elab::elab::{DearCall, Spent};
    use antt_elab::report::DeclKind;
    use antt_elab::session::Status;

    fn declaration(name: &str, steps: u64, micros: u64, calls: &[(&str, u64, bool)]) -> DeclReport {
        let mut d = DeclReport::new(
            name.into(),
            DeclKind::Definition,
            Default::default(),
            Status::Admitted,
        );
        d.steps.elaboration = steps;
        d.counters.elab_micros = micros;
        let tactic_calls = calls
            .iter()
            .map(|&(tactic, steps, gave_the_term)| DearCall {
                tactic: tactic.into(),
                at: Default::default(),
                steps,
                gave_the_term,
            })
            .collect();
        d.spent = Some(Box::new(Spent {
            tactic_calls,
            ..Spent::default()
        }));
        d
    }

    fn rows(calls: &Calls<'_>) -> Vec<String> {
        let mut out = Vec::new();
        calls.write(&mut out, 7).unwrap();
        let text = String::from_utf8(out).unwrap();
        text.lines()
            .map(|it| it.strip_prefix("proof-tactic-v1 7 ").unwrap().to_owned())
            .collect()
    }

    #[test]
    fn splits_a_family_by_tactic_and_result() {
        let a = declaration(
            "a",
            100,
            1000,
            &[("grind", 60, false), ("search", 30, true)],
        );
        let b = declaration("b", 10, 7, &[("grind", 5, false), ("grind", 1, true)]);
        let mut plain = declaration("c", 40, 90, &[]);
        plain.spent = None;
        let mut reused = declaration("d", 1000, 50, &[("grind", 900, false)]);
        reused.reused = true;
        let mut calls = Calls::default();
        for d in [&a, &b, &plain, &reused] {
            calls.add("answers", "m", d);
        }
        calls.add("proofs", "m", &b);
        // Other families have only declarations among the dearest.
        let need = declaration("n", 90, 5000, &[("simp", 80, false)]);
        calls.add("needs.lemma", "m", &need);
        assert_eq!(
            rows(&calls),
            [
                "begin",
                "failed answers grind 2 65 603",
                "gave answers grind 1 1 0",
                "gave answers search 1 30 300",
                "failed proofs grind 1 5 3",
                "gave proofs grind 1 1 0",
                "rest answers - 4 54 244",
                "rest proofs - 1 4 4",
                "declaration needs.lemma 5000 0 90 1 80 m n",
                "declaration answers 1000 0 100 1 60 m a",
                "declaration answers 90 0 40 0 0 m c",
                "declaration answers 7 0 10 1 5 m b",
                "declaration proofs 7 0 10 1 5 m b",
                "end 12",
            ]
        );
        // All steps of the fresh ones, and all time.
        assert_eq!(65 + 1 + 30 + 54, 100 + 10 + 40);
        assert_eq!(603 + 300 + 244, 1000 + 7 + 90 + 50);
    }

    #[test]
    fn impossible_numbers_never_exceed_the_declaration() {
        let more = declaration("a", 10, u64::MAX, &[("x", 8, true), ("y", u64::MAX, false)]);
        let none = declaration("b", 0, 9, &[("x", 5, true)]);
        let mut calls = Calls::default();
        calls.add("proofs", "m", &more);
        calls.add("proofs", "m", &none);
        let sum = |f: fn(&Part) -> u64| {
            calls
                .kept
                .values()
                .map(|it| u128::from(f(it)))
                .sum::<u128>()
        };
        assert_eq!(sum(|it| it.steps), 10);
        assert!(sum(|it| it.micros) <= u128::from(u64::MAX));
        assert_eq!(calls.rest["proofs"].steps, 0);
        assert_eq!(calls.kept.len(), 2);
    }

    #[test]
    fn keeps_the_dearest_in_order_and_names_them_in_one_word() {
        let all: Vec<_> = (1..=80)
            .map(|n| declaration("f x\ny", 10, n * 7 % 81, &[]))
            .collect();
        let mut calls = Calls::default();
        for d in &all {
            calls.add("goals", "a b", d);
        }
        let rows = rows(&calls);
        assert_eq!(rows.len(), DEAREST + 2);
        assert_eq!(rows[1], "declaration goals 80 0 10 0 0 a?b f?x?y");
        assert_eq!(rows[DEAREST], "declaration goals 51 0 10 0 0 a?b f?x?y");
        assert_eq!(rows[DEAREST + 1], "end 30");
    }
}
