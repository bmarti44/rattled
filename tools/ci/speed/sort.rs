// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Sorts four million numbers with a quicksort of its own, and again with the library's.

fn insertion(items: &mut [u64]) {
    for i in 1..items.len() {
        let item = items[i];
        let mut j = i;
        while j > 0 && items[j - 1] > item {
            items[j] = items[j - 1];
            j -= 1;
        }
        items[j] = item;
    }
}

fn quicksort(items: &mut [u64]) {
    if items.len() <= 16 {
        insertion(items);
        return;
    }
    let (a, b, c) = (items[0], items[items.len() / 2], items[items.len() - 1]);
    let pivot = a.min(b).max(a.max(b).min(c));
    let (mut low, mut high) = (0, items.len() - 1);
    loop {
        while items[low] < pivot {
            low += 1;
        }
        while items[high] > pivot {
            high -= 1;
        }
        if low >= high {
            break;
        }
        items.swap(low, high);
        low += 1;
        high -= 1;
    }
    let (left, right) = items.split_at_mut(low);
    quicksort(left);
    quicksort(right);
}

fn digest(items: &[u64]) -> u64 {
    let mut sum = 0u64;
    for &item in items {
        sum = sum.wrapping_mul(31).wrapping_add(item);
    }
    sum
}

// plain: #[unconfined]
pub fn main() {
    let mut seed = std::env::args().count() as u64;
    let mut first: Vec<u64> = Vec::new();
    for _ in 0..4_000_000 {
        seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        first.push(seed >> 20);
    }
    let mut second = first.clone();
    quicksort(&mut first);
    second.sort();
    println!("{} {}", digest(&first), digest(&second));
}
