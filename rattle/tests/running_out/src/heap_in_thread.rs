// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Linux puts its blocks just below the thread's stack, so their addresses are close to the stack's limit.

use std::thread;

fn fill() -> usize {
    let mut blocks = Vec::new();
    for number in 0..100u8 {
        let mut block: Vec<u8> = Vec::with_capacity(1 << 26);
        block.push(number);
        blocks.push(block);
    }
    blocks.len()
}

fn main() {
    println!("{:?}", thread::spawn(|| fill()).join());
}
