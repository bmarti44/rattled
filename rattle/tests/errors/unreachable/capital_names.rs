// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Rust makes a new variable of each of these, with a warning, so the test always succeeds.

mod limits {
    pub const LOWEST: u8 = 1;
    pub enum Level { Low, High }
}
use limits::Level;

fn in_a_match(number: u8) -> u8 {
    match number {
        LOWEST => 1,
    }
}

fn in_a_field(number: Option<u8>) -> u8 {
    match number {
        Some(LOWEST) => 1,
        None => 2,
        Some(_) => 3,
    }
}

fn in_a_condition(level: Level) -> u8 {
    if let High = level { 1 } else { 2 }
}

fn in_a_loop(mut numbers: Vec<u8>) {
    while let Some(LOWEST) = numbers.pop() {}
}

fn in_a_let_else(number: Option<u8>) -> u8 {
    let Some(Number) = number else { return 0 };
    Number
}

fn in_matches(number: u8) -> bool {
    matches!(number, LOWEST)
}

fn before_a_pattern(number: u8) -> u8 {
    match number { Small @ 0..=9 => Small, _ => 0 }
}

fn after_a_line(number: u8) -> u8 {
    match number { _LOWEST => 1 }
}

fn main() {}
