// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! From the edition of 2024 on, an `extern "C"` block is `unsafe`.

extern "C" {
    fn abs(number: i32) -> i32;
}
