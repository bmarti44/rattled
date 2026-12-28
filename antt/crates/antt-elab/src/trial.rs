// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! TRIAL. For a measurement alone.

/// The build whose checked files this one takes as its own, so that a change to the trial doesn't need the library's
/// proof again. The file is on the machine that measures, and nowhere else.
pub(crate) fn stands_in_for() -> Option<String> {
    let build = std::fs::read_to_string("/tmp/antt-trial/build").ok()?;
    Some(build.trim().to_string()).filter(|it| !it.is_empty())
}
