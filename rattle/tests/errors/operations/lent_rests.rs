// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A guard gets the rest of an array only to read it, so it can't lend the variable for that itself.

fn first(numbers: &mut [u8; 3]) {
    match numbers {
        [_, rest @ ..] if format!("{:?}", &rest).len() > 1 => rest[0] = 9,
        _ => {}
    }
}

/// What it points to can be lent.
fn second(numbers: &mut [u8; 3]) {
    match numbers {
        [_, rest @ ..] if format!("{:?}", &*rest).len() > 1 => rest[0] = 9,
        _ => {}
    }
}

fn main() {
    let mut numbers = [1, 2, 3];
    first(&mut numbers);
    second(&mut numbers);
    println!("{numbers:?}");
}
