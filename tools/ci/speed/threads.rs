// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Four threads count the primes below six million. An atomic counter hands out pieces.

use std::sync::Arc;
use std::sync::atomic::{AtomicU64, Ordering};
use std::thread;

const PIECE: u64 = 1000;

fn is_prime(n: u64) -> bool {
    if n < 2 || n % 2 == 0 {
        return n == 2;
    }
    let mut by = 3;
    while by * by <= n {
        if n % by == 0 {
            return false;
        }
        by += 2;
    }
    true
}

fn count(next: &AtomicU64, end: u64) -> u64 {
    let mut found = 0;
    loop {
        let start = next.fetch_add(PIECE, Ordering::Relaxed);
        if start >= end {
            return found;
        }
        for n in start..start + PIECE {
            if is_prime(n) {
                found += 1;
            }
        }
    }
}

// plain: #[unconfined]
pub fn main() {
    let end = std::env::args().count() as u64 * 6_000_000;
    let next = Arc::new(AtomicU64::new(0));
    let mut threads: Vec<thread::JoinHandle<u64>> = Vec::new();
    for _ in 0..4 {
        let next = next.clone();
        threads.push(thread::spawn(move || count(&next, end)));
    }
    let mut found = 0;
    for thread in threads {
        found += thread.join().unwrap(); // plain: found += thread.join();
    }
    println!("{found}");
}
