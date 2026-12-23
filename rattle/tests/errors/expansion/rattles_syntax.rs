// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Where Rust's grammar ends a fragment earlier, another rule could match there.

macro_rules! is_pattern {
    ($pattern:pat) => {
        true
    };
    ($($other:tt)*) => {
        false
    };
}

const PINNED: bool = is_pattern!(pin x);
const LATER: bool = is_pattern!(a | pin x);

const NAMED_PIN: bool = is_pattern!(pin) && is_pattern!((pin, x));
