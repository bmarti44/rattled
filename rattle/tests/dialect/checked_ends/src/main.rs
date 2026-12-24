// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// A map's or a set's `range` compares its ends by `==` and `>`, and not by `cmp`.

use std::cmp::Ordering;
use std::collections::{BTreeMap, BTreeSet};
use std::ops::Bound::{Excluded, Included, Unbounded};

/// Its `cmp` goes the other way than its `<`, against the rules.
struct Odd(u8);

impl PartialEq for Odd {
    fn eq(&self, other: &Self) -> bool {
        print!("{} == {}, ", self.0, other.0);
        self.0 == other.0
    }
}

impl Eq for Odd {}

impl PartialOrd for Odd {
    fn partial_cmp(&self, other: &Self) -> Option<Ordering> {
        print!("{} against {}, ", self.0, other.0);
        self.0.partial_cmp(&other.0)
    }
}

impl Ord for Odd {
    fn cmp(&self, other: &Self) -> Ordering {
        print!("cmp {} {}, ", self.0, other.0);
        other.0.cmp(&self.0)
    }
}

fn main() {
    // Rust checks no range of a map that never had an entry.
    let (mut map, mut set) = (BTreeMap::from([(Odd(5), 0)]), BTreeSet::from([Odd(5)]));
    (map.pop_first(), set.pop_first());
    println!("{}", map.range(Odd(1)..Odd(9)).count());
    println!("{}", map.range(Odd(1)..=Odd(1)).count());
    println!("{}", map.range(Odd(1)..).count());
    println!("{}", map.range((Excluded(Odd(1)), Excluded(Odd(9)))).count());
    println!("{}", map.range((Excluded(Odd(1)), Included(Odd(1)))).count());
    println!("{}", map.range((Unbounded, Excluded(Odd(1)))).count());
    println!("{}", map.range_mut((Excluded(Odd(1)), Excluded(Odd(9)))).count());
    println!("{}", set.range(Odd(1)..Odd(9)).count());
    println!("{}", set.range((Excluded(Odd(1)), Excluded(Odd(9)))).count());
}
