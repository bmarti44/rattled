// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// An item can't take the name of a variable in one of the library's macros.

#[derive(Debug)]
struct __value;

fn main() {
    dbg!(__value);
}
