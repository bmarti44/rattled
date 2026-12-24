// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! No machine has this much.

fn main() {
    let numbers: Vec<u64> = Vec::with_capacity(usize::MAX);
    println!("{}", numbers.capacity());
}
