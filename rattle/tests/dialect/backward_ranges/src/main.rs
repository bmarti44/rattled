// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// A backward range panics, also on a map or a set whose last element was removed.

use std::collections::{BTreeMap, BTreeSet};
use std::ops::Bound::Excluded;

fn main() {
    let (mut map, mut set) = (BTreeMap::from([(1u8, 2u8)]), BTreeSet::from([1u8]));
    map.remove(&1);
    set.remove(&1);
    println!("{} {} {}", map.range(2..2).count(), map.range_mut(2..=3).count(), set.range(4..).count());

    let equal = (Excluded(2), Excluded(2));
    let count = match std::env::args().nth(1).unwrap().as_str() {
        "map" => map.range(3..2).count(),
        "map_excluded" => map.range(equal).count(),
        "map_mut" => map.range_mut(3..=2).count(),
        "map_mut_excluded" => map.range_mut(equal).count(),
        "set" => set.range(3..2).count(),
        _ => set.range(equal).count(),
    };
    println!("it went on: {count}");
}
