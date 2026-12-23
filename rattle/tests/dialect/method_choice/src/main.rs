// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Which method a call or a path finds, where the library's types and methods differ from Rust's. Rust
//! prints the same.

mod arguments;
mod hidden;
mod paths;
mod polls;

fn main() {
    arguments::show();
    hidden::show();
    paths::show();
    polls::show();
}
