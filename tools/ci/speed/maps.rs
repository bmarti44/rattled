// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Fills a hash map and an ordered map with numbers, looks them up, and takes some out again.

use std::collections::{BTreeMap, HashMap};

fn next(seed: &mut u64) -> u64 {
    *seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
    (*seed >> 33) % 1_000_000
}

// plain: #[unconfined]
pub fn main() {
    let start = std::env::args().count() as u64;
    let mut hashed: HashMap<u64, u64> = HashMap::new();
    let mut ordered: BTreeMap<u64, u64> = BTreeMap::new();
    let mut seed = start;
    for i in 0..1_000_000 {
        let key = next(&mut seed);
        hashed.insert(key, i);
        ordered.insert(key, i);
    }
    let (mut found, mut sum) = (0u64, 0u64);
    for _ in 0..2_000_000 {
        let key = next(&mut seed);
        if let Some(value) = hashed.get(&key) {
            found += 1;
            sum += *value;
        }
        if let Some(value) = ordered.get(&key) {
            sum += *value;
        }
    }
    let mut removed = 0u64;
    for _ in 0..500_000 {
        let key = next(&mut seed);
        if hashed.remove(&key).is_some() {
            removed += 1;
        }
        if ordered.remove(&key).is_some() {
            removed += 1;
        }
    }
    let mut digest = 0u64;
    for (key, value) in &ordered {
        digest = digest.wrapping_mul(31).wrapping_add(*key ^ *value);
    }
    println!("{found} {sum} {removed} {} {} {digest}", hashed.len(), ordered.len());
}
