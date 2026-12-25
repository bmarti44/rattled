// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Prints the order in which a map walks some keys, and on a second line that in which a set of the other kind
//! does. With an argument, it fixes the seeds first.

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
    let mut lines = String::new();
    for key in loose.keys() {
        lines.push_str(&format!(" {key}"));
    }
    lines.push('\n');
    for key in &lawful {
        lines.push_str(&format!(" {key}"));
    }
    println!("{lines}");
}
