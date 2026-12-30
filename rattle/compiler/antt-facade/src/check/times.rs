// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Report what AnTT already counted, once per attempt. Durations from concurrent
//! workers overlap. Never use them to decide what to admit or what to keep.

use std::io::Write;
use std::time::Instant;

use antt_elab::session::LibraryChecked;

const KEEP: usize = 8;

#[derive(Clone, Copy, Default)]
struct Work {
    count: u64,
    reused: u64,
    elab: u64,
    kernel: u64,
}

impl Work {
    fn add(&mut self, other: Work) {
        self.count = self.count.saturating_add(other.count);
        self.reused = self.reused.saturating_add(other.reused);
        self.elab = self.elab.saturating_add(other.elab);
        self.kernel = self.kernel.saturating_add(other.kernel);
    }

    fn micros(self) -> u64 {
        self.elab.saturating_add(self.kernel)
    }
}

#[derive(Default)]
struct Slowest<'a>(Vec<(Work, &'a str, &'a str)>);

impl<'a> Slowest<'a> {
    fn consider(&mut self, work: Work, module: &'a str, name: &'a str) {
        let us = work.micros();
        if us == 0 {
            return;
        }
        let i = self.0.partition_point(|(w, _, _)| w.micros() >= us);
        if i < KEEP {
            self.0.truncate(KEEP - 1);
            self.0.insert(i, (work, module, name));
        }
    }

    fn write(&self, out: &mut dyn Write, pid: u32, kind: &str) -> std::io::Result<()> {
        for &(w, module, name) in &self.0 {
            writeln!(
                out,
                "antt-time-v1 {pid} {kind} {} {} {} {} {} {}",
                w.count,
                w.reused,
                w.elab,
                w.kernel,
                label(module),
                label(name)
            )?;
        }
        Ok(())
    }
}

// Names come from the input. Keep each field a single short word, even in CI logs.
fn label(name: &str) -> String {
    if name.is_empty() {
        return "-".to_owned();
    }
    name.chars()
        .take(160)
        .map(|c| {
            if c.is_ascii_alphanumeric() || matches!(c, '_' | '.' | '-') {
                c
            } else {
                '?'
            }
        })
        .collect()
}

pub(super) fn start() -> Option<Instant> {
    std::env::var_os("RATTLED_PROOF_TIMES")
        .is_some_and(|v| v == "1")
        .then(Instant::now)
}

pub(super) fn report(began: Instant, checked: &LibraryChecked, threads: usize) {
    let elapsed = began.elapsed().as_micros();
    let mut total = Work::default();
    let mut modules = Slowest::default();
    let mut declarations = Slowest::default();
    // Elapsed includes opening unused modules and sometimes starting over.
    // Neither appears in the final list of modules.
    let first = checked.first_attempt.iter().flat_map(|a| &a.modules);
    for module in first.chain(&checked.opened_for_nothing).chain(&checked.modules) {
        let mut work = Work::default();
        for decl in &module.decls {
            let w = Work {
                count: 1,
                reused: u64::from(decl.reused),
                elab: decl.counters.elab_micros,
                kernel: decl.counters.kernel_micros,
            };
            work.add(w);
            declarations.consider(w, &module.name, &decl.name);
        }
        total.add(work);
        modules.consider(work, &module.name, "");
    }
    let pid = std::process::id();
    let mut out = std::io::stderr().lock();
    let _ = writeln!(
        out,
        "antt-time-v1 {pid} check {threads} {elapsed} {} {} {} {}",
        total.count, total.reused, total.elab, total.kernel
    );
    let _ = modules.write(&mut out, pid, "module");
    let _ = declarations.write(&mut out, pid, "declaration");
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bounds_and_orders_the_report() {
        let mut top = Slowest::default();
        top.consider(Work::default(), "empty", "empty");
        assert!(top.0.is_empty());
        for n in (1..=30).rev().chain([50, 25]) {
            top.consider(
                Work {
                    elab: n,
                    kernel: n,
                    ..Work::default()
                },
                "a\nb",
                "f::x",
            );
        }
        let mut out = Vec::new();
        top.write(&mut out, 7, "declaration").unwrap();
        let lines = String::from_utf8(out).unwrap();
        let rows = lines.lines().collect::<Vec<_>>();
        assert_eq!(rows.len(), KEEP);
        assert_eq!(rows[0], "antt-time-v1 7 declaration 0 0 50 50 a?b f??x");
        assert_eq!(top.0.last().unwrap().0.micros(), 50);
        assert_eq!(label(&"α".repeat(500)).len(), 160);
    }

    #[test]
    fn keeps_parallel_times_separate() {
        let mut w = Work {
            count: 1,
            reused: 0,
            elab: 13,
            kernel: 2,
        };
        w.add(Work {
            count: 2,
            reused: 1,
            elab: 10,
            kernel: 7,
        });
        assert_eq!((w.count, w.reused, w.elab, w.kernel), (3, 1, 23, 9));
        w.add(Work {
            kernel: u64::MAX,
            ..Work::default()
        });
        assert_eq!(w.micros(), u64::MAX);
    }
}
