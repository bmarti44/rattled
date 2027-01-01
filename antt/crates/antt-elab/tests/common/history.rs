// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A record after each completed history. The runner gives one private file to each named test.
//! The file only reports. It never chooses a case or changes the outcome of a comparison.

pub(crate) fn finished(record: impl FnOnce() -> serde_json::Value) {
    use std::io::Write as _;
    let Some(path) = std::env::var_os("ANTT_HISTORY_LOG") else {
        return;
    };
    let row = record();
    static WRITE: std::sync::Mutex<()> = std::sync::Mutex::new(());
    let _writing = WRITE.lock().expect("a whole record");
    let mut file = std::fs::OpenOptions::new()
        .append(true)
        .open(path)
        .expect("the history log");
    writeln!(file, "{row}").expect("a record of the history");
}
