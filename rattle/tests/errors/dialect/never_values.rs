// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// A pattern can say the type of a value that never comes, but it still has to say all of it, and to fit.

#![allow(unused, unreachable_code)]

fn open_payload() -> u8 {
    let Some(x) = return 1 else { return 2 };
    3
}

fn open_arm() -> u8 {
    match return 1 {
        Some(x) => 3,
        None => 4,
    }
}

fn refutable() -> u8 {
    let Some::<u8>(x) = return 1;
    x
}

fn missing_arm() -> u8 {
    match return 1 {
        Some::<u8>(x) => x,
    }
}

fn arms_that_differ() -> u8 {
    match return 1 {
        true => 3,
        1u8 => 4,
        _ => 5,
    }
}

// A `ref` borrows the value as it is.

fn borrowed() -> u8 {
    let Some::<u8>(ref x) = return 1 else { return 2 };
    3
}

fn borrowed_in_one_arm() -> u8 {
    match return 1 {
        Some::<u8>(x) => x,
        ref all => 4,
    }
}

// These are fine.

fn written() -> u8 {
    let Some::<u8>(x) = return 1 else { return 2 };
    let Some(y): Option<u8> = return 1 else { return 2 };
    x + y
}

fn main() {}
