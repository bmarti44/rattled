// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Opt-in diagnostics after checking. Count the whole distribution, including
//! the short declarations that don't appear among the eight slowest.
//! Names classify work approximately. They never direct any prover operation.

use std::collections::BTreeMap;
use std::io::Write;

use antt_elab::session::{DeclReport, ModuleReport};

use super::{Work, label};

// See goals/src/library.rt and proof-terms/src/{builder/merging,certificate/entry}.rt.
// A piece or a layer is part of its parent library.
fn library(module: &str) -> Option<(&str, &str)> {
    let (owner, tail) = module.strip_prefix("Rattle-")?.split_once("-crate-")?;
    Some((owner, tail.split(['.', '-']).next()?))
}

fn need(name: &str) -> &'static str {
    let Some((base, last)) = name.rsplit_once('-') else {
        return "needs.other";
    };
    match last {
        "lemma" => "needs.lemma",
        "goal" => "needs.goal",
        "subject" => "needs.subject",
        "needs" => "needs.record",
        "found" => "needs.found",
        "certificate" => "needs.certificate",
        "tables" | "types" | "callees" | "steps" | "claims" | "cuts" => "needs.tables",
        _ if !last.is_empty() && last.bytes().all(|c| c.is_ascii_digit()) => {
            match base.rsplit('-').next() {
                Some("known") => "needs.known",
                Some("callee") => "needs.callee",
                Some("cut" | "from" | "steps") => "needs.cuts",
                _ => "needs.other",
            }
        }
        _ => "needs.other",
    }
}

fn family(part: &str, name: &str) -> &'static str {
    match part {
        "needs" => need(name),
        "answers" => "answers",
        "proofs" => "proofs",
        "invariants" => "invariants",
        "goals" => "goals",
        "given" => "given",
        "theorems" => "theorems",
        "gathered" => "gathered",
        "src" => "src",
        _ => "other",
    }
}

#[derive(Default)]
struct Row {
    work: Work,
    small_us: u64,
    max_us: u64,
    // Fresh reports only. A reused report's historical steps don't measure this run.
    elab: u64,
    kernel: u64,
    generated: u64,
    metas: u64,
    phases: [u64; 6],
}

impl Row {
    fn add(&mut self, d: &DeclReport) {
        let w = Work {
            count: 1,
            reused: u64::from(d.reused),
            elab: d.counters.elab_micros,
            kernel: d.counters.kernel_micros,
        };
        self.work.add(w);
        self.max_us = self.max_us.max(w.micros());
        if w.micros() < 10_000 {
            self.small_us = self.small_us.saturating_add(w.micros());
        }
        if d.reused {
            return;
        }
        self.elab = self.elab.saturating_add(d.steps.elaboration);
        self.kernel = self.kernel.saturating_add(d.steps.kernel);
        self.generated = self.generated.saturating_add(d.steps.generated);
        self.metas = self
            .metas
            .saturating_add(u64::from(d.counters.metas_created));
        for (total, step) in self.phases.iter_mut().zip(d.steps.phases.0) {
            *total = total.saturating_add(step);
        }
    }
}

/// Emit a bounded block only for checks that contain generated obligations.
/// Put the totals in the header so a reader can detect a partial or mixed block.
pub(super) fn write(
    out: &mut dyn Write,
    pid: u32,
    total: Work,
    first: &[ModuleReport],
    unused: &[ModuleReport],
    current: &[ModuleReport],
) -> std::io::Result<()> {
    let Some(owner) = current.iter().chain(first).find_map(|module| {
        let (owner, part) = library(&module.name)?;
        (part == "needs" && !module.decls.is_empty()).then_some(owner)
    }) else {
        return Ok(());
    };
    let mut rows = BTreeMap::<&str, Row>::new();
    for (parts, fixed) in [
        (first, Some("abandoned")),
        (unused, Some("unused")),
        (current, None),
    ] {
        for module in parts {
            let part = library(&module.name)
                .filter(|(name, _)| *name == owner)
                .map_or("", |(_, part)| part);
            for d in &module.decls {
                let key = fixed.unwrap_or_else(|| family(part, &d.name));
                rows.entry(key).or_default().add(d);
            }
        }
    }
    writeln!(
        out,
        "proof-family-v1 {pid} begin {} {} {} {} {}",
        label(owner),
        total.count,
        total.reused,
        total.elab,
        total.kernel
    )?;
    for (key, r) in rows {
        let w = r.work;
        let [sig, terms, unify, clauses, confirm, zonk] = r.phases;
        writeln!(
            out,
            "proof-family-v1 {pid} {key} {} {} {} {} {} {} {} {} {} {} {sig} {terms} {unify} {clauses} {confirm} {zonk}",
            w.count,
            w.reused,
            w.elab,
            w.kernel,
            r.small_us,
            r.max_us,
            r.elab,
            r.kernel,
            r.generated,
            r.metas
        )?;
    }
    writeln!(out, "proof-family-v1 {pid} end")
}

#[cfg(test)]
mod tests {
    use super::*;
    use antt_elab::report::DeclKind;
    use antt_elab::session::Status;

    #[test]
    fn matches_parts_and_suffixes() {
        assert_eq!(library("Rattle-p-crate-needs.piece1"), Some(("p", "needs")));
        assert_eq!(
            library("Rattle-p-crate-needs-?.piece0"),
            Some(("p", "needs"))
        );
        assert_eq!(library("Rattle-p-types"), None);
        assert_eq!(need("a-b-lemma"), "needs.lemma");
        assert_eq!(need("a-b-callee-10"), "needs.callee");
        assert_eq!(need("a-b-callee-10-goal"), "needs.goal");
        assert_eq!(need("a-b-from-7"), "needs.cuts");
        assert_eq!(need("a-b-known-x"), "needs.other");
    }

    #[test]
    fn includes_every_report_and_omits_historical_steps() {
        let mut m = ModuleReport::new("Rattle-a-crate-needs.piece1".to_string());
        let mut d = DeclReport::new(
            "a-lemma".into(),
            DeclKind::Definition,
            Default::default(),
            Status::Admitted,
        );
        d.steps.elaboration = 7;
        d.steps.phases.0[2] = 7;
        d.counters.elab_micros = 10;
        d.counters.kernel_micros = 21;
        m.decls.push(d.clone());
        d.reused = true;
        m.decls.push(d);
        let modules = [m];
        let (total, _, _) = super::super::work_in(&modules, &modules, &modules);
        let mut out = Vec::new();
        write(&mut out, 5, total, &modules, &modules, &modules).unwrap();
        let lines = String::from_utf8(out).unwrap();
        let mut it = lines.lines();
        assert_eq!(it.next(), Some("proof-family-v1 5 begin a 6 3 60 126"));
        for name in ["abandoned", "needs.lemma", "unused"] {
            assert_eq!(
                it.next().unwrap(),
                format!("proof-family-v1 5 {name} 2 1 20 42 62 31 7 0 0 0 0 0 7 0 0 0")
            );
        }
        assert_eq!(it.next(), Some("proof-family-v1 5 end"));
        assert_eq!(it.next(), None);
    }
}
