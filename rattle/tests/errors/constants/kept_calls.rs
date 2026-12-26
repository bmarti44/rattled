// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A borrowed call lasts for good only if it is one that Rust keeps, and its arguments are constant.

use std::ops::RangeInclusive;

fn up_to(last: u32) -> &'static RangeInclusive<u32> {
    &(1..=last)
}

fn of_a_call() -> &'static RangeInclusive<u32> {
    &(1..=u32::MAX.count_ones())
}

fn size_of_a_value() -> &'static usize {
    &size_of_val(&3u32)
}

fn main() {}
