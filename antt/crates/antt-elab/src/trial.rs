// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! TRIAL. For a measurement alone.

/// The build whose checked files this one takes as its own, so that a change to the trial doesn't need the library's
/// proof again. The file is on the machine that measures, and nowhere else.
pub(crate) fn stands_in_for() -> Option<String> {
    let build = std::fs::read_to_string("/tmp/antt-trial/build").ok()?;
    Some(build.trim().to_string()).filter(|it| !it.is_empty())
}

/// Page faults, and microseconds in the program and in the system, of all threads.
pub static USAGE: std::sync::OnceLock<fn() -> (i64, i64, i64)> = std::sync::OnceLock::new();

/// Says when the process came to this place, and what it had used by then.
pub fn mark(what: &str) {
    static BEGAN: std::sync::OnceLock<std::time::Instant> = std::sync::OnceLock::new();
    let began = BEGAN.get_or_init(std::time::Instant::now);
    if std::env::var_os("TRIAL_PHASES").is_some() {
        let (faults, own, systems) = USAGE.get().map_or((0, 0, 0), |it| it());
        let at = began.elapsed().as_secs_f64();
        eprintln!("phase\t{what}\t{at:.4}\t{faults}\t{own}\t{systems}");
    }
}
