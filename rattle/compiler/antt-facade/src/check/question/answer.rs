// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! What a step keeps of antt's answer, each part by a sum. The same question has to get the same answer in another process and on
//! another machine, or none could be kept. So ../../../../../../tools/ci/both_ways.py compares these within a whole run.
//!
//! That is all that antt returns, and all that it leaves in the step's folder. The compiler writes the rest of a step's outputs
//! from values of its own, and a kept answer wouldn't change those. Records of the crates below are left out. The step only
//! hands them on, and its question doesn't name them.

use std::collections::BTreeSet;
use std::io;
use std::path::Path;

use antt_text::hash::Digest;

use crate::check::question::folder::LIST;
use crate::check::question::own::HOSTS;
use crate::check::question::own::files_below;
use crate::check::question::sum::start_of;
use crate::check::question::sum::sum;
use crate::records::IN_CACHE;
use crate::records::Records;
use crate::report::Accepted;
use crate::report::Report;

/// In the words of a mark. `others` are the records that the check was given, unless they are part of its question, and `files` has
/// the sum of what [`compared`] found in the step's folder.
pub(super) fn said(report: &Report, others: &Records, folder: &Path, files: Digest) -> String {
    let Ok(Accepted { interface, computed, described }) = &report.0 else {
        // A step that fails keeps nothing.
        return "answer no".to_string();
    };
    let mut record = Records::default();
    let interface = record.take_from(interface);
    record.take_from(&std::fs::read(folder.join(IN_CACHE)).unwrap_or_default());
    record.0.retain(|it| !others.0.contains(it));
    let parts = [
        ("interface", sum(&interface)),
        ("record", sum(&record)),
        ("computed", sum(computed)),
        ("described", sum(described)),
        ("files", files),
    ];
    String::from_iter(["answer".to_string()].into_iter().chain(parts.map(|(name, it)| format!(" {name}={}", start_of(it)))))
}

/// Compares what both ways left in their folders, byte for byte. It returns the sum of that, or what differs.
pub(super) fn compared(today: &Path, by_bytes: &Path) -> io::Result<Result<Digest, String>> {
    let (one, other) = (files_below(today)?, files_below(by_bytes)?);
    if let Some(place) = one.symmetric_difference(&other).next() {
        return Ok(Err(format!("only one of them leaves the file {}", place.display())));
    }
    // The first has others' records too, and the second a sum of that. The last is the host's.
    let apart = BTreeSet::from([IN_CACHE, LIST, HOSTS].map(Path::new));
    let mut sums = Vec::new();
    for place in &one {
        let bytes = std::fs::read(today.join(place))?;
        if bytes != std::fs::read(by_bytes.join(place))? {
            return Ok(Err(format!("they leave different files {}", place.display())));
        }
        if !apart.contains(place.as_path()) {
            sums.push((place, sum(&bytes)));
        }
    }
    Ok(Ok(sum(&sums)))
}
