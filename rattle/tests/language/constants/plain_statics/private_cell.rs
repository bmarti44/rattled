// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A constant can't read another crate's private static either, if that may hold a cell.

use counter::Seen;

const SEEN: Seen = counter::count();
const NUMBER: u32 = counter::count().0;

fn main() {
    counter::add();
    println!("{} {}", SEEN.0, NUMBER);
}
