// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// A range knows its least and its greatest value, however long it is, and that it is sorted.

use std::ops::Range;

/// Generic code that only knows an iterator goes through a reference. This walks the range.
fn most<T: Ord>(mut range: Range<T>) -> Option<T>
where
    Range<T>: Iterator<Item = T>,
{
    range.by_ref().max()
}

fn is_rising<T: PartialOrd>(mut range: Range<T>) -> bool
where
    Range<T>: Iterator<Item = T>,
{
    range.by_ref().is_sorted()
}

fn main() {
    let far = 1u64 << 40;
    println!("{:?} {:?} {}", (3..far).min(), (3..far).max(), (3..far).is_sorted());
    println!("{:?} {:?} {}", (3..=far).min(), (3..=far).max(), (3..=far).is_sorted());
    println!("{:?} {:?}", (i128::MIN..=i128::MAX).min(), (i128::MIN..=i128::MAX).max());
    println!("{:?} {:?} {:?}", (0..usize::MAX).max(), ('a'..='\u{10ffff}').max(), ('a'..'\u{e000}').max());

    println!("{:?} {:?} {}", (3..3).min(), (3..3).max(), (3..3).is_sorted());
    println!("{:?} {:?} {:?} {:?}", (5..3).min(), (5..3).max(), (5..=3).min(), (5..=3).max());

    let (mut open, mut closed) = (0u8..5, 0u8..=1);
    (open.next(), open.next_back(), closed.next());
    println!("{:?} {:?} {:?} {:?}", open.clone().min(), open.max(), closed.clone().min(), closed.clone().max());
    closed.next();
    println!("{:?} {:?} {}", closed.clone().min(), closed.clone().max(), closed.is_sorted());

    println!("{:?} {:?} {}", most(3..9), most('b'..'b'), is_rising(3u8..9));
    let mut left = 0..4;
    println!("{:?} {left:?} {:?}", left.by_ref().max(), (0..4).rev().max());
}
