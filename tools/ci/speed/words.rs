// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Makes a text of five million words, counts how often each occurs, and prints the most frequent ones.

use std::collections::HashMap;

const PARTS: [&str; 16] =
    ["ka", "To", "mi", "Re", "su", "no", "Ha", "li", "ve", "Du", "po", "en", "Ar", "is", "ul", "om"];

// plain: #[unconfined]
pub fn main() {
    let mut seed = std::env::args().count() as u64;
    let mut text = String::new();
    for i in 0..5_000_000 {
        seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        let mut bits = (seed >> 40) as usize;
        for _ in 0..2 + bits % 3 {
            bits /= 5;
            text.push_str(PARTS[bits % 16]);
        }
        text.push_str(if i % 10 == 9 { ".\n" } else { " " });
    }

    let mut counts: HashMap<String, u64> = HashMap::new();
    let mut letters = 0;
    for line in text.lines() {
        for word in line.trim_end_matches('.').split_whitespace() {
            let word = word.to_lowercase();
            letters += word.chars().count();
            *counts.entry(word).or_insert(0) += 1;
        }
    }
    let mut sorted: Vec<(u64, String)> = Vec::new();
    for (word, count) in counts {
        sorted.push((count, word));
    }
    sorted.sort();
    println!("{} words, {letters} letters", sorted.len());
    for (count, word) in sorted.iter().rev().take(10) {
        println!("{word:<10}{count:>8}");
    }
}
