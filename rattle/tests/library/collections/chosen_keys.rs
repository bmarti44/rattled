// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Keys that collided under every seed of an earlier hasher: a block of 16 bytes whose second word is the
//! multiplier, and blocks that are swapped and offset by it. Under each of a few seeds, at most a few of 4,096
//! such keys share both a home, from a hash's low 12 bits, and a tag, from its top 8.

use std::hash::{FoldHasher, Hasher};

const MULTIPLIER: u64 = 0x9e37_79b9_7f4a_7c15;

fn most_alike<F: Fn(u64, &mut FoldHasher)>(seed: u64, write: F) -> usize {
    let mut seen = Vec::new();
    for key in 0..4096 {
        // A hasher whose state depends on the seed.
        let mut hasher = FoldHasher::default();
        hasher.write_u64(seed);
        write(key, &mut hasher);
        let hash = hasher.finish();
        seen.push(hash & 0xfff | hash >> 56 << 12);
    }
    seen.sort();
    let (mut most, mut run) = (1, 1);
    for pair in seen.windows(2) {
        run = if pair[0] == pair[1] { run + 1 } else { 1 };
        most = most.max(run);
    }
    most
}

/// Each block whose bit in the key is set has its words swapped, and offset by the multiplier.
fn swapped(blocks: &[(u64, u64)], key: u64, hasher: &mut FoldHasher) {
    let mut bytes = Vec::new();
    for (at, &(first, second)) in blocks.iter().enumerate() {
        let is_swapped = key >> at as u32 & 1 == 1;
        let (first, second) = if is_swapped { (second ^ MULTIPLIER, first ^ MULTIPLIER) } else { (first, second) };
        bytes.extend_from_slice(&first.to_le_bytes());
        bytes.extend_from_slice(&second.to_le_bytes());
    }
    hasher.write(&bytes);
}

fn main() {
    let mut blocks = [(0u64, 0u64); 12];
    let mut random = 1u64;
    for block in &mut blocks {
        random = random.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        let first = random;
        random = random.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        *block = (first, random);
    }
    for seed in 1..6 {
        let wide = most_alike(seed, |key, hasher| hasher.write_u128((MULTIPLIER as u128) << 64 | key as u128));
        let block = most_alike(seed, |key, hasher| {
            let mut bytes = key.to_le_bytes().to_vec();
            bytes.extend_from_slice(&MULTIPLIER.to_le_bytes());
            hasher.write(&bytes);
        });
        let both = most_alike(seed, |key, hasher| swapped(&blocks, key, hasher));
        assert!(wide.max(block).max(both) <= 4, "{wide}, {block} and {both} keys alike under seed {seed}");
    }
}
