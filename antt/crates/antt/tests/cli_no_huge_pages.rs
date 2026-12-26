// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: these tests are for Linux only, and the second is new.

//! A running `antt` has transparent huge pages turned off, however its allocator was built, unless ANTT_HUGE_PAGES is set.
//! Linux only: other systems have none.
#![cfg(target_os = "linux")]

mod common;

use std::io::{Read, Write};
use std::process::{Command, Stdio};

/// What `/proc` says of a running antt, with this value of ANTT_HUGE_PAGES or without it.
fn status_with(huge_pages: Option<&str>) -> String {
    let mut antt = Command::new(common::antt_program());
    match huge_pages {
        Some(value) => antt.env("ANTT_HUGE_PAGES", value),
        None => antt.env_remove("ANTT_HUGE_PAGES"),
    };
    let mut antt = antt
        .arg("lsp")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .expect("antt starts");
    let ask = r#"{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"capabilities":{}}}"#;
    let mut to = antt.stdin.take().expect("a pipe");
    write!(to, "Content-Length: {}\r\n\r\n{ask}", ask.len()).expect("antt reads");
    // (once it answers, `main` has begun)
    let mut from = antt.stdout.take().expect("a pipe");
    from.read_exact(&mut [0]).expect("antt answers");
    let status = std::fs::read_to_string(format!("/proc/{}/status", antt.id()));
    drop(to);
    antt.wait().expect("antt ends");
    status.expect("the process's status")
}

#[test]
fn a_running_antt_gets_no_huge_pages() {
    let status = status_with(None);
    assert!(status.contains("THP_enabled:\t0"), "{status}");
}

#[test]
fn with_the_variable_the_system_decides() {
    let status = status_with(Some("1"));
    assert!(status.contains("THP_enabled:\t1"), "{status}");
}
