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
    if std::env::var_os("TRIAL_PHASES").is_some() {
        let (faults, own, systems) = USAGE.get().map_or((0, 0, 0), |it| it());
        let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH);
        let at = now.map_or(0.0, |it| it.as_secs_f64());
        let line = format!("phase\t{what}\t{at:.4}\t{faults}\t{own}\t{systems}\n");
        _ = std::io::Write::write_all(&mut std::io::stderr(), line.as_bytes());
        if std::env::var("TRIAL_STOPS_AT").is_ok_and(|it| it == what) {
            std::thread::sleep(std::time::Duration::from_secs(600));
        }
    }
}
