// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A literal can name only a struct by an associated type.

use std::ops::Neg;

struct Number;

enum Sign {
    Minus,
}

impl Neg for Number {
    type Output = Sign;

    fn neg(self) -> Sign {
        Self::Output {}
    }
}

impl Neg for &Number {
    type Output = u8;

    fn neg(self) -> u8 {
        Self::Output { value: 1 }
    }
}

impl Neg for &mut Number {
    type Output = u8;

    fn neg(self) -> u8 {
        Self::Missing { value: 1 }
    }
}
