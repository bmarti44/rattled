// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Arms that look as if they could never run, but do, or that are allowed not to. And names with a capital
// first letter that may be variables.

#![allow(non_snake_case)]

use left::{left_name, left_rate};
use right::{right_name, right_rate};
use std::io::ErrorKind;
use std::num::IntErrorKind;
use std::sync::atomic::Ordering;

#[derive(Clone, Copy, PartialEq, Eq)]
struct Wrapped(u8);

#[derive(Clone, Copy, PartialEq, Eq)]
enum Level {
    Low,
    High,
    Exact(u8),
}

enum Never {}

struct Point {
    X: u8,
    Y: u8,
}

mod limits {
    pub const LOWEST: u8 = 1;
    pub const PAIR: super::Wrapped = super::Wrapped(4);
}
use limits::*;

const SAME: u8 = LOWEST;
const ALSO_LOW: Level = Level::Low;

fn by_number(number: usize) -> u8 {
    match number {
        0..=9 => 1,
        10..=0xFFFF_FFFF => 2,
        _ => 3,
    }
}

fn by_letter(letter: char) -> u8 {
    match letter {
        '\0'..='\u{D7FF}' => 1,
        '\u{E000}' => 2,
        '\u{E001}'..='\u{10FFFF}' => 3,
    }
}

fn by_signed(number: i8) -> u8 {
    match number {
        -128..=-1 => 1,
        0 => 2,
        0..=126 => 3,
        _ => 4,
    }
}

fn by_text(text: &str) -> u8 {
    match text {
        "a" | "b" => 1,
        "b" | "c" => 2,
        "" => 3,
        _ => 4,
    }
}

fn by_float(number: f64) -> u8 {
    match number {
        0.0 => 1,
        0.0..=1.0 => 2,
        f64::NEG_INFINITY..0.0 => 3,
        _ => 4,
    }
}

fn by_slice(slice: &[u8]) -> u8 {
    match slice {
        [1, ..] => 1,
        [.., 1] => 2,
        [_, _, _, ..] => 3,
        [1 | 2, 1 | 2] => 4,
        [_, ..] => 5,
        [] => 6,
    }
}

fn by_array(array: [bool; 2]) -> u8 {
    match array {
        [true, _] => 1,
        [_, true] => 2,
        [false, false] => 3,
    }
}

fn by_guard(number: Option<u8>) -> u8 {
    match number {
        Some(it) if it > 9 => 1,
        Some(it) if it > 9 || it < 3 => 2,
        Some(_) => 3,
        None => 4,
    }
}

fn by_constant(pair: (u8, Level, Wrapped)) -> u8 {
    match pair {
        (SAME, ALSO_LOW, _) => 1,
        (_, Level::Low, PAIR) => 2,
        (2 | LOWEST, Level::Low | Level::High, Wrapped(4)) => 3,
        (_, Level::Exact(..=7), Wrapped(0..=9)) => 4,
        (_, Level::Exact(7..), Wrapped(9)) => 5,
        (..) => 6,
    }
}

fn by_kind(kind: ErrorKind) -> u8 {
    match kind {
        ErrorKind::NotFound => 1,
        ErrorKind::PermissionDenied | ErrorKind::NotFound => 2,
        _ => 3,
    }
}

// Rust demands the last arm of these two, since such an enum may get more variants.
fn by_ordering(ordering: Ordering) -> u8 {
    match ordering {
        Ordering::Relaxed => 1,
        Ordering::Release | Ordering::Acquire => 2,
        Ordering::AcqRel => 3,
        Ordering::SeqCst => 4,
        _ => 5,
    }
}

fn by_number_error(text: &str) -> u8 {
    match text.parse::<i8>().map_err(|error| error.kind().clone()) {
        Ok(_) => 0,
        Err(IntErrorKind::Empty) => 1,
        Err(IntErrorKind::InvalidDigit) => 2,
        Err(IntErrorKind::PosOverflow | IntErrorKind::NegOverflow) => 3,
        Err(IntErrorKind::Zero) => 4,
        Err(_) => 5,
    }
}

// Both macros write `$crate::NAME`.
fn by_crate(text: &str) -> u8 {
    match text {
        left_name!() => 1,
        right_name!() => 2,
        _ => 3,
    }
}

fn by_crate_inside(pair: (Option<&str>, f64)) -> u8 {
    match pair {
        (Some(left_name!()), left_rate!()) => 1,
        (Some(right_name!()), left_rate!()) => 2,
        (Some(left_name!()), right_rate!()) => 3,
        _ => 4,
    }
}

fn by_reference(level: &Option<Box<Level>>) -> u8 {
    match level {
        Some(level) if **level == Level::Low => 1,
        &Some(_) => 2,
        &None => 3,
    }
}

fn of_nothing(result: Result<u8, Never>) -> u8 {
    match result {
        Ok(it) => it,
        Err(never) => match never {},
    }
}

macro_rules! or_zero {
    ($value:expr, $wanted:pat => $result:expr) => {
        match $value {
            $wanted => $result,
            _ => 0,
        }
    };
}

fn allowed(level: Level) -> u8 {
    match level {
        Level::Low => 1,
        Level::High | Level::Exact(_) => 2,
        #[allow(unused, unreachable_patterns)]
        Level::Exact(9) => 3,
        #[allow(unsafe_code, unreachable_patterns)]
        Level::Exact(8) => 5,
        // A comment between them.
        #[cfg_attr(all(), expect(unreachable_patterns))]
        _ => 4,
        #[allow(unreachable_patterns, /* they are the same */ unused_variables)]
        level => 5,
    }
}

fn with_capitals(X: u8, (Y, _): (u8, u8)) -> u8 {
    let Sum = X + Y;
    let double = |Z: u8| Z * 2;
    let mut total = 0;
    for N in [Sum, double(Sum)] {
        total += N;
    }
    total
}

fn of_fields(point: Option<Point>) -> u8 {
    match point {
        Some(Point { X, Y: 0 }) => X,
        Some(Point { X, ref Y }) if X > 9 => *Y,
        Some(Point { mut X, .. }) => {
            X += 1;
            X
        }
        None => 0,
    }
}

fn main() {
    println!("{} {} {}", by_number(9), by_number(10), by_number(1 << 40));
    println!("{} {} {}", by_letter('a'), by_letter('\u{E000}'), by_letter('\u{1F600}'));
    println!("{} {} {} {}", by_signed(-128), by_signed(0), by_signed(5), by_signed(127));
    println!("{} {} {} {}", by_text("b"), by_text("c"), by_text(""), by_text("d"));
    println!("{} {} {} {}", by_float(-0.0), by_float(0.5), by_float(-1.0), by_float(f64::NAN));
    println!(
        "{} {} {} {} {} {}",
        by_slice(&[1, 5]),
        by_slice(&[5, 1]),
        by_slice(&[5, 1, 5]),
        by_slice(&[2, 2]),
        by_slice(&[5]),
        by_slice(&[]),
    );
    println!("{} {} {}", by_array([true; 2]), by_array([false, true]), by_array([false; 2]));
    println!(
        "{} {} {} {}",
        by_guard(Some(10)),
        by_guard(Some(2)),
        by_guard(Some(5)),
        by_guard(None),
    );
    println!(
        "{} {} {} {} {} {}",
        by_constant((1, Level::Low, Wrapped(0))),
        by_constant((2, Level::Low, Wrapped(4))),
        by_constant((2, Level::High, Wrapped(4))),
        by_constant((0, Level::Exact(7), Wrapped(9))),
        by_constant((0, Level::Exact(8), Wrapped(9))),
        by_constant((0, Level::High, Wrapped(9))),
    );
    println!(
        "{} {} {}",
        by_kind(ErrorKind::NotFound),
        by_kind(ErrorKind::PermissionDenied),
        by_kind(ErrorKind::TimedOut),
    );
    println!(
        "{} {} {}",
        by_reference(&Some(Box::new(Level::Low))),
        by_reference(&Some(Box::new(Level::High))),
        by_reference(&None),
    );
    println!("{} {}", of_nothing(Ok(5)), or_zero!(3, it => it));
    println!("{} {}", or_zero!(3, 4 => 1), matches!(LOWEST, _));
    println!("{} {}", allowed(Level::High), with_capitals(1, (2, 3)));
    println!(
        "{} {} {}",
        of_fields(Some(Point { X: 3, Y: 0 })),
        of_fields(Some(Point { X: 10, Y: 7 })),
        of_fields(Some(Point { X: 5, Y: 7 })),
    );
    println!(
        "{} {} {} {}",
        by_ordering(Ordering::Relaxed),
        by_ordering(Ordering::Acquire),
        by_ordering(Ordering::AcqRel),
        by_ordering(Ordering::SeqCst),
    );
    println!(
        "{} {} {} {}",
        by_number_error("5"),
        by_number_error(""),
        by_number_error("x"),
        by_number_error("500"),
    );
    println!("{} {} {}", by_crate("a"), by_crate("b"), by_crate("c"));
    println!(
        "{} {} {} {}",
        by_crate_inside((Some("a"), 1.5)),
        by_crate_inside((Some("b"), 1.5)),
        by_crate_inside((Some("a"), 2.5)),
        by_crate_inside((Some("b"), 2.5)),
    );
}
