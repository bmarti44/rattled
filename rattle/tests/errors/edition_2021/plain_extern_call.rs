// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! What an `extern "C"` block declares is unsafe to call, also where the block needs no `unsafe`.

extern "C" {
    fn abs(number: i32) -> i32;
}

fn plain() -> i32 {
    abs(-1)
}
