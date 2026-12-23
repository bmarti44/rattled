// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Which side of `==` each value is on, where the impl can tell.

use std::cell::Cell;

struct Item<'a> {
    name: char,
    calls: &'a Cell<u32>,
}

impl PartialEq for Item<'_> {
    fn eq(&self, other: &Self) -> bool {
        self.calls.set(self.calls.get() + 1);
        print!("{}={} ", self.name, other.name);
        self.name.eq_ignore_ascii_case(&other.name)
    }
}

fn items<'a>(names: &str, calls: &'a Cell<u32>) -> Vec<Item<'a>> {
    names.chars().map(|name| Item { name, calls }).collect()
}

fn main() {
    let calls = Cell::new(0);
    let (slice, start, end) = (items("abc", &calls), items("AB", &calls), items("BC", &calls));
    println!("{}", slice.strip_prefix(start.as_slice()).map_or(9, |it| it.len()));
    println!("{}", slice.strip_suffix(end.as_slice()).map_or(9, |it| it.len()));
    println!("{}", slice.strip_prefix(end.as_slice()).map_or(9, |it| it.len()));
    println!("{}", slice.starts_with(&end) || slice.ends_with(&start));
    println!("{}", slice.starts_with(&start) && slice.ends_with(&end));
    println!("{}", slice.contains(&end[1]));
    println!("{}", calls.get());
}
