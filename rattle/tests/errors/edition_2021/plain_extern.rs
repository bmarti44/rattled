// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Only an `unsafe extern` block can say which of its functions are safe.

extern "C" {
    fn abs(number: i32) -> i32;
    safe fn labs(number: i64) -> i64;
    unsafe fn llabs(number: i64) -> i64;
}

extern "Rattle" {
    fn linked(number: i32) -> i32;
}
