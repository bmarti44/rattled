// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A function that only takes a raw pointer keeps its borrowed constants too. To compute one that is a tuple,
//! the crate's rule needs `const_eval = True`.

const PAIR: (u8, u8) = (1, 2);

fn first(_pointer: *const u8) -> u8 {
    let pair = &PAIR;
    pair.0
}

fn main() {
    let byte = 0u8;
    assert!(first(&raw const byte) == 1);
}
