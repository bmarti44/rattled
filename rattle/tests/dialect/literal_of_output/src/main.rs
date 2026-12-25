// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A struct's literal or pattern can name the struct by an associated type.

use std::ops::Add;

#[derive(Clone, Copy, Debug, PartialEq)]
struct Point<T> {
    x: T,
    y: T,
}

impl<T: Add<Output = T>> Add for Point<T> {
    type Output = Point<T>;

    fn add(self, other: Self) -> Self::Output {
        Self::Output { x: self.x + other.x, y: self.y + other.y }
    }
}

trait Shape {
    type Corner;
    const SIDES: u8;

    fn corner(&self) -> Self::Corner;
    fn left(&self) -> u8;
}

struct Square(u8);

impl Shape for Square {
    type Corner = Point<u8>;
    const SIDES: u8 = 4;

    fn corner(&self) -> Self::Corner {
        Self::Corner { y: Self::SIDES, x: self.0 }
    }

    fn left(&self) -> u8 {
        let Self::Corner { x, .. } = self.corner();
        x
    }
}

enum Either {
    Left { value: u8 },
}

impl Either {
    fn new() -> Self {
        Self::Left { value: 3 }
    }
}

fn main() {
    let sum = Point { x: 1u8, y: 2 } + Point { x: 3, y: 4 };
    assert_eq!(sum, Point { x: 4, y: 6 });
    assert_eq!(Square(7).left(), 7);
    let Either::Left { value } = Either::new();
    assert_eq!(value, 3);
}
