// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A check in the code is enough to call a function that has a `requires`.

fn checked_mean(a: u32, b: u32) -> Option<u32> {
    if a <= 10000 && b <= 10000 {
        Some(weights::mean(a, b))
    } else {
        None
    }
}

fn main() {
    assert!(checked_mean(2500, 5000) == Some(38) && checked_mean(1, 10001).is_none());
}
