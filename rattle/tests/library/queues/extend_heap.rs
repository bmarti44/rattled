// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Random library seed 1343000, case 253. Adding each item separately exchanged the last two.
//! The vector shows the order in which the heap would drop them.

use std::collections::BinaryHeap;

fn main() {
    let mut heap = BinaryHeap::new();
    heap.push(0u8);
    heap.push(2);
    let mut more = BinaryHeap::new();
    more.push(1u8);
    more.push(3);
    more.push(3);
    heap.extend(more);
    println!("{:?}", heap.into_vec());
}
