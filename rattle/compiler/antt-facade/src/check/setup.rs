// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Elapsed time on the caller's path around one ordinary theorem check.
//! Keep the samples with the project. A held project can predate this proof.

use std::io::Write;
use std::time::Instant;

use super::times;

pub(crate) struct Setup(Option<Box<Clock>>);

struct Clock {
    began: Instant,
    loaded: Instant,
    last: Instant,
    spans: Vec<(&'static str, u128)>,
}

impl Default for Setup {
    fn default() -> Self {
        Self(times::start().map(|began| {
            Box::new(Clock {
                began,
                loaded: began,
                last: began,
                spans: Vec::new(),
            })
        }))
    }
}

impl Setup {
    pub(crate) fn loaded(&mut self) {
        if let Some(clock) = &mut self.0 {
            clock.loaded = Instant::now();
        }
    }

    // Only Authored::add_invariants calls Project::type_by. It calls it twice.
    pub(crate) fn invariants(&mut self) {
        if let Some(clock) = &mut self.0
            && clock.spans.is_empty()
        {
            clock.spans.push((
                "inputs",
                clock.loaded.duration_since(clock.began).as_micros(),
            ));
            clock.last = clock.loaded;
            self.mark("generate");
        }
    }

    fn last(&self) -> Option<&'static str> {
        self.0.as_ref()?.spans.last().map(|span| span.0)
    }

    // Project::run starts delivering libraries after send_ahead and dismissing the pool.
    pub(crate) fn delivery(&mut self) {
        if self.last() == Some("generate") {
            self.mark("link");
        }
    }

    pub(super) fn ordinary(&mut self) {
        if self.last() == Some("link") {
            self.mark("deliver");
        } else {
            self.0 = None;
        }
    }

    pub(crate) fn mark(&mut self, name: &'static str) {
        if let Some(clock) = &mut self.0 {
            let now = Instant::now();
            clock
                .spans
                .push((name, now.duration_since(clock.last).as_micros()));
            clock.last = now;
        }
    }

    // Omit check_modules and the existing timing report. A retry has its own timing rows.
    pub(super) fn resume(&mut self) {
        if let Some(clock) = &mut self.0 {
            clock.last = Instant::now();
        }
    }

    pub(super) fn report(self) {
        let Some(clock) = self.0 else { return };
        // Held projects bypass ordinary(). A project with no interface has no hash span.
        if !clock.spans.iter().any(|s| s.0 == "deliver")
            || !clock.spans.iter().any(|s| s.0 == "hash")
        {
            return;
        }
        let mut out = Vec::new();
        let _ = write!(out, "proof-setup-v1 {}", std::process::id());
        for (name, micros) in clock.spans {
            let _ = write!(out, " {name}={micros}");
        }
        out.push(b'\n');
        let _ = std::io::stderr().write_all(&out);
    }
}
