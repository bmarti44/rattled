// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! `include_bytes!` takes any file, and gives an array.

static EVERY: &[u8; 256] = include_bytes!("every.bin");
const EMPTY: &[u8] = include_bytes!("empty.bin");

macro_rules! read {
    () => { include_bytes!("inner/text.txt") };
}

fn main() {
    for (index, byte) in EVERY.iter().enumerate() {
        assert_eq!(index, *byte as usize);
    }
    assert!(EMPTY.is_empty());
    assert_eq!(read!(), b"text\n");

    let text = include_bytes!(r"inner/text.txt",);
    assert_eq!(text.len(), 5);
    assert_eq!(text.as_slice(), include_str!("inner/text.txt").as_bytes());
}
