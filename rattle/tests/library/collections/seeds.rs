// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Prints the order in which two maps walk the same keys. With an argument, it fixes the seeds first.

use std::collections::HashMap;
use std::collections::hash_map::fix_seeds;
use std::lang::rust::native;

fn main() {
    if std::env::args().nth(1).is_some() {
        fix_seeds();
    }
    let mut loose = HashMap::new();
    let mut lawful: native::HashSet<u64> = native::HashSet::default();
    for key in 0..100u64 {
        loose.insert(key, ());
        lawful.insert(key);
    }
    let mut line = String::new();
    for key in loose.keys().chain(&lawful) {
        line.push_str(&format!(" {key}"));
    }
    println!("{line}");
}
