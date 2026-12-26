// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! What Rust accepts and the dialect has no impl for gets a message that says so.

use std::ops::Shr;

struct Meters(f64);

impl From<f64> for Meters {
    fn from(length: f64) -> Self {
        Meters(length)
    }
}

fn into_meters() -> Option<Meters> {
    let length: Result<Meters, _> = 2.5.try_into();
    length.ok()
}

fn bounded<T: TryFrom<f64>>(length: f64) -> Option<T> {
    T::try_from(length).ok()
}

fn by_a_bound() -> Option<Meters> {
    bounded::<Meters>(2.5)
}

fn by_a_path() -> bool {
    Meters::try_from(2.5).is_ok()
}

fn length(numbers: &[u8]) -> usize {
    let part: &_ = &numbers[..];
    part.len()
}

fn shifted(number: u8, places: u8) -> u8 {
    (&number).shr(&places)
}

fn main() {
    println!("{} {}", into_meters().is_some(), by_a_bound().is_some());
    println!("{} {} {}", by_a_path(), length(&[1, 2]), shifted(8, 1));
}
