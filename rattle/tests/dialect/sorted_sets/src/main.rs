// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// A new set sorts its elements by `<`, and a new map its keys by `cmp`.

use std::cmp::Ordering;
use std::collections::{BTreeMap, BTreeSet};

/// Its `cmp` goes the other way than its `<`, against the rules. The letter tells equal ones apart.
#[derive(Debug, Clone, Copy)]
struct Odd(u8, char);

impl PartialEq for Odd {
    fn eq(&self, other: &Self) -> bool {
        self.0 == other.0
    }
}

impl Eq for Odd {}

impl PartialOrd for Odd {
    fn partial_cmp(&self, other: &Self) -> Option<Ordering> {
        self.0.partial_cmp(&other.0)
    }
}

impl Ord for Odd {
    fn cmp(&self, other: &Self) -> Ordering {
        other.0.cmp(&self.0)
    }
}

fn main() {
    let few = [Odd(2, 'a'), Odd(1, 'b'), Odd(3, 'c'), Odd(1, 'd'), Odd(2, 'e')];
    println!("{:?}", BTreeSet::from(few));
    println!("{:?}", few.into_iter().collect::<BTreeSet<_>>());
    println!("{:?}", BTreeMap::from(few.map(|key| (key, key.1))));
    println!("{:?}", few.into_iter().map(|key| (key, key.1)).collect::<BTreeMap<_, _>>());

    // These need more than one node.
    let many: [Odd; 200] = std::array::from_fn(|index| Odd((index * 7 % 150) as u8, if index < 150 { 'a' } else { 'b' }));
    for set in [BTreeSet::from(many), many.into_iter().collect()] {
        assert!(set.iter().map(|key| key.0).eq(0..150));
        println!("{} {:?}", set.len(), set.iter().filter(|key| key.1 == 'b').map(|key| key.0).take(5).collect::<Vec<_>>());
    }

    println!("{:?} {:?}", BTreeSet::<Odd>::from([]), Vec::<Odd>::new().into_iter().collect::<BTreeSet<_>>());
    println!("{:?}", BTreeSet::from(["b", "c", "a", "b"].map(String::from)));
}
