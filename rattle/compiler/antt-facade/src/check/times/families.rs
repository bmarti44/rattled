// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Opt-in diagnostics after checking. Count the whole distribution, including
//! the short declarations that don't appear among the eight slowest.
//! Names classify work approximately. They never direct any prover operation.

use std::collections::BTreeMap;
use std::io::Write;

use antt_elab::session::{DeclReport, ModuleReport};

use super::{Work, label, tactics};

// See goals/src/library.rt and proof-terms/src/{builder/merging,certificate/entry}.rt.
// A piece or a layer is part of its parent library.
fn library(module: &str) -> Option<(&str, &str)> {
    let (owner, tail) = module.strip_prefix("Rattle-")?.split_once("-crate-")?;
    Some((owner, tail.split(['.', '-']).next()?))
}

fn need(name: &str) -> &'static str {
    // An opening adds its number to the end of a declaration name.
    let name = name
        .rsplit_once("-in-")
        .filter(|(_, n)| !n.is_empty() && n.bytes().all(|c| c.is_ascii_digit()))
        .map_or(name, |(base, _)| base);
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
                Some("cut" | "from" | "steps" | "cancel") => "needs.cuts",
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
/// Returns the calls of tactics in the same declarations, for rows of their own.
pub(super) fn write<'a>(
    out: &mut dyn Write,
    pid: u32,
    total: Work,
    first: &'a [ModuleReport],
    unused: &'a [ModuleReport],
    current: &'a [ModuleReport],
) -> std::io::Result<Option<tactics::Calls<'a>>> {
    // An abandoned attempt may list even files it never opened.
    let attempted = first.iter().filter(|m| !m.decls.is_empty());
    let mut owners = current.iter().chain(attempted).filter_map(|module| {
        let (owner, part) = library(&module.name)?;
        // A checked file can supply all obligations while authored proofs change.
        // Only this check's declaration reports contribute to the counters below.
        (part == "needs"
            && (!module.decls.is_empty()
                || module
                    .origin
                    .taken_from_its_file()
                    .is_some_and(|(_, admitted, _)| admitted != 0)))
        .then_some(owner)
    });
    let Some(owner) = owners.next() else {
        return Ok(None);
    };
    // Avoid charging several crates to whichever happened to come first.
    let mixed = owners.any(|name| name != owner);
    let mut rows = BTreeMap::<&str, Row>::new();
    let mut calls = tactics::Calls::default();
    for (parts, fixed) in [
        (first, Some("abandoned")),
        (unused, Some("unused")),
        (current, None),
    ] {
        for module in parts {
            let part = library(&module.name)
                .filter(|(name, _)| mixed || *name == owner)
                .map_or("", |(_, part)| part);
            for d in &module.decls {
                let key = fixed.unwrap_or_else(|| family(part, &d.name));
                rows.entry(key).or_default().add(d);
                calls.add(key, &module.name, d);
            }
        }
    }
    if rows.is_empty() {
        return Ok(None);
    }
    writeln!(
        out,
        "proof-family-v1 {pid} begin {} {} {} {} {}",
        if mixed { "-".to_owned() } else { label(owner) },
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
    writeln!(out, "proof-family-v1 {pid} end")?;
    Ok(Some(calls))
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
        assert_eq!(need("a-b-callee-0-in-2"), "needs.callee");
        assert_eq!(need("a-b-callee-0-in-x"), "needs.other");
        assert_eq!(need("a-b-callee-0-in-"), "needs.other");
        assert_eq!(need("a-b-callee-10-goal"), "needs.goal");
        assert_eq!(need("a-b-from-7"), "needs.cuts");
        assert_eq!(need("a-b-cancel-7-in-1"), "needs.cuts");
        assert_eq!(need("a-b-known-x"), "needs.other");
    }

    #[test]
    fn a_checked_file_can_supply_the_obligations_of_a_fresh_proof() {
        let mut needs = ModuleReport::new("Rattle-p-crate-needs".to_string());
        needs.origin = antt_elab::session::ModuleOrigin::Artifact {
            items: 27,
            declarations: 12,
            notes: Vec::new(),
        };
        let mut out = Vec::new();
        write(
            &mut out,
            7,
            Work::default(),
            &[],
            &[],
            std::slice::from_ref(&needs),
        )
        .unwrap();
        assert!(out.is_empty());
        let mut proof = ModuleReport::new("Rattle-p-crate-proofs".to_string());
        let mut d = DeclReport::new(
            "case".into(),
            DeclKind::Definition,
            Default::default(),
            Status::Admitted,
        );
        d.counters.kernel_micros = 42;
        proof.decls.push(d);
        let mut modules = [needs, proof];
        let (total, _, _) = super::super::work_in(&[], &[], &modules);
        write(&mut out, 7, total, &[], &[], &modules).unwrap();
        let block = String::from_utf8(out).unwrap();
        assert!(block.starts_with("proof-family-v1 7 begin p 1 0 0 42\n"));
        assert!(block.contains("proof-family-v1 7 proofs 1 0 0 42 "));
        assert_eq!(block.lines().count(), 3);

        let mut abandoned = ModuleReport::new("Rattle-q-crate-needs".to_string());
        abandoned.origin = antt_elab::session::ModuleOrigin::Artifact {
            items: 1,
            declarations: 1,
            notes: Vec::new(),
        };
        let mut retry = Vec::new();
        write(&mut retry, 7, total, &[abandoned], &[], &modules).unwrap();
        assert_eq!(retry, block.as_bytes());

        modules[0].origin = antt_elab::session::ModuleOrigin::Artifact {
            items: 0,
            declarations: 0,
            notes: Vec::new(),
        };
        let mut out = Vec::new();
        write(&mut out, 7, total, &[], &[], &modules).unwrap();
        assert!(out.is_empty());
    }

    #[test]
    fn mixed_obligations_have_no_single_owner() {
        let module = |name: &str| {
            let mut m = ModuleReport::new(name.to_string());
            m.decls.push(DeclReport::new(
                "f-lemma".into(),
                DeclKind::Definition,
                Default::default(),
                Status::Admitted,
            ));
            m
        };
        let report = |modules: &[ModuleReport]| {
            let (total, _, _) = super::super::work_in(&[], &[], modules);
            let mut out = Vec::new();
            write(&mut out, 3, total, &[], &[], modules).unwrap();
            String::from_utf8(out).unwrap()
        };
        assert!(report(&[module("Rattle-foo-crate-src")]).is_empty());
        let out = report(&[
            module("Rattle-x-crate-needs"),
            module("Rattle-y-crate-needs"),
        ]);
        assert!(out.starts_with("proof-family-v1 3 begin - 2 0 0 0\n"));
        assert!(out.contains("proof-family-v1 3 needs.lemma 2 0 0 0 "));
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
