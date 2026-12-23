// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// In 2021, `into_iter()` gives references to a boxed slice's elements.

fn sizes(numbers: Box<[u64]>) -> usize {
    let mut total = 0;
    for number in numbers.into_iter() {
        total += std::mem::size_of_val(&number);
    }
    total
}

fn others(numbers: Box<[u64]>, list: Vec<u64>, array: [u64; 2]) -> u64 {
    let mut total = 0;
    for number in numbers.iter() {
        total += number;
    }
    for number in numbers.into_vec().into_iter() {
        total += number;
    }
    list.into_iter().chain(array.into_iter()).sum::<u64>() + total
}

fn main() {}
