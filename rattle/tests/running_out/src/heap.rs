// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Its blocks would take 6 GiB.

fn main() {
    let mut blocks = Vec::new();
    for number in 0..100u8 {
        let mut block: Vec<u8> = Vec::with_capacity(1 << 26);
        block.push(number);
        blocks.push(block);
    }
    println!("{}", blocks.len());
}
