// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Check that rustc, musl, rust-lld and llvm-profdata can exchange a profile.

#[inline(never)]
fn probe(value: u32) -> u32 {
    if value == 7 { 13 } else { value }
}

fn main() {
    assert_eq!(probe(std::hint::black_box(7)), 13);
}
