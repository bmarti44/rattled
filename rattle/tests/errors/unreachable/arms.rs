// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Each function has one arm that can never run.

enum Color {
    Red,
    Green,
    Mixed(u8, bool),
}

const LIMIT: u8 = 7;
const NAME: &str = "a";

fn after_a_wildcard(number: u8) -> u8 {
    match number {
        1 => 1,
        _ => 2,
        3 => 3,
    }
}

fn after_a_variable(number: u8) -> u8 {
    match number {
        other => other,
        _ => 2,
    }
}

fn twice(number: u8) -> u8 {
    match number {
        LIMIT => 1,
        7 => 2,
        _ => 3,
    }
}

fn inside_a_range(number: i32) -> u8 {
    match number {
        ..=0 => 1,
        0.. => 2,
        5..=9 => 3,
    }
}

fn after_each_part(number: u8) -> u8 {
    match number {
        0..=9 => 1,
        10..=19 => 2,
        5..=15 => 3,
        _ => 4,
    }
}

fn after_each_variant(color: &Color) -> u8 {
    match color {
        Color::Red | Color::Green => 1,
        Color::Mixed(..) => 2,
        _ => 3,
    }
}

fn in_fields(color: Color) -> u8 {
    match color {
        Color::Mixed(_, true) => 1,
        Color::Mixed(0..=9, _) => 2,
        Color::Mixed(5, false) => 3,
        _ => 4,
    }
}

fn after_alternatives(pair: (bool, bool)) -> u8 {
    match pair {
        (true, _) | (_, true) => 1,
        (true, true) | (false, true) => 2,
        (false, false) => 3,
    }
}

fn text_twice(text: &str) -> u8 {
    match text {
        "a" => 1,
        "b" => 2,
        "a" => 3,
        _ => 4,
    }
}

fn constant_twice(text: Option<&str>) -> u8 {
    match text {
        Some(NAME) => 1,
        None => 2,
        Some(NAME) => 3,
        _ => 4,
    }
}

fn float_twice(number: f64) -> u8 {
    match number {
        1.5 => 1,
        1.50 => 2,
        _ => 3,
    }
}

fn longer_slice(slice: &[u8]) -> u8 {
    match slice {
        [] => 0,
        [_, ..] => 1,
        [1, 2] => 2,
    }
}

fn with_a_guard(number: Option<u8>) -> u8 {
    match number {
        Some(_) => 1,
        None => 2,
        Some(it) if it > 3 => 3,
    }
}

fn allowed_elsewhere(number: u8) -> u8 {
    match number {
        #[allow(unreachable_patterns)]
        _ => 1,
        2 => 2,
        #[allow(unused_variables)]
        3 => 3,
    }
}

fn beside_comments(number: u8) -> u8 {
    match number {
        _ => 1,
        // It isn't in `unreachable_patterns`.
        2 => 2,
        /* #[allow(unreachable_patterns)] */
        3 => 3,
    }
}

macro_rules! evaluated {
    ($it:expr) => {
        $it
    };
}

fn passed_to_a_macro(number: u8) -> u8 {
    evaluated!(match number {
        _ => 1,
        2 => 2,
    })
}

fn main() {}
