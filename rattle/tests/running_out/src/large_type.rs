// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! `first` needs room for a table that no machine holds, though it never makes one.

use std::hint::black_box;

const SIDE: usize = 4_000_000_000;

fn make<T>() -> T {
    loop {}
}

fn first<T>(is_wanted: bool) -> u8 {
    if is_wanted {
        let _table: [[T; SIDE]; SIDE] = make();
    }
    7
}

fn main() {
    println!("{}", first::<u64>(black_box(false)));
}
