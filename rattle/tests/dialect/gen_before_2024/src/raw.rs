// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A file can write `r#gen` throughout.

pub fn number() -> u8 {
    let r#gen = 5;
    r#gen + 1
}
