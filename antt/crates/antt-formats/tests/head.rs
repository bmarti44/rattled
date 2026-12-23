// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: shortened.

//! A header has one line of each key, but for the keys that hold a list. antt-core's reader goes by the same rule.

use antt_formats::envelope::{FORMAT, LINE_KEYS};
use antt_formats::head::Stated;

const REPEATED: [&str; 9] = [
    "import", "saw", "stands", "written", "passes", "applies", "covers", "asked", "limits",
];

/// A line of this key that the reader takes.
fn line(key: &str) -> String {
    let val = match key {
        "antt-checked" | "antt-source-only" => return format!("--@ {key} {FORMAT}\n"),
        "exports" => "sha256:00 sha256:00",
        "import" | "saw" => "M - -",
        "stands" => "1 0",
        "written" => "M =",
        "passes" => "pub item s n",
        "applies" => "pub item s n g",
        "covers" => "pub x",
        "asked" => "written x",
        "limits" => "steps 1 bytes 1 nodes 1",
        "natives" | "walked" | "unused" | "handles" => "",
        "holes" | "axioms" | "rests-on" => "[]",
        "skipped" => "[1]",
        "refused" => "[\"x\"]",
        "reads" => "incomplete",
        "interface" => "{}",
        "over-parts" => return "--@ over-parts\n".into(),
        _ => "0",
    };
    format!("--@ {key} {val}\n")
}

/// The refusal of a header that has a line of each key, and two of `twice`.
fn refusal(twice: &str) -> Option<String> {
    let lines = LINE_KEYS.iter().filter(|it| it.0 != "antt-source-only");
    let header: String = lines
        .map(|&(key, _)| line(key).repeat(1 + usize::from(key == twice)))
        .collect();
    Stated::parse(header.as_bytes()).err()
}

#[test]
fn a_second_line_of_a_key_is_refused() {
    assert_eq!(refusal("none"), None);
    for (key, _) in LINE_KEYS {
        match key {
            // (behind these lines not every line is read)
            "head" | "interface" | "body" => assert!(refusal(key).is_some(), "{key}"),
            "antt-source-only" => {}
            _ if REPEATED.contains(&key) => assert_eq!(refusal(key), None, "{key}"),
            _ => assert_eq!(refusal(key), Some(format!("two {key} lines"))),
        }
    }
}

/// Each of the two states the format, and says what the file is.
#[test]
fn a_checked_file_is_no_source_only_mark() {
    let [checked, mark] = ["antt-checked", "antt-source-only"].map(line);
    let all = |key: &str| Stated::parse(line(key).as_bytes()).err();
    assert_eq!(all("antt-source-only"), None);
    for both in [[&*checked, &mark], [&mark, &checked]] {
        let refused = Stated::parse(both.concat().as_bytes()).err();
        let why = "both an antt-checked and an antt-source-only line";
        assert_eq!(refused.as_deref(), Some(why));
    }
}
