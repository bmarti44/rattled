// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Nor can a `const` block, whose value would then depend on when it is computed.

fn first_count() -> counter::Seen {
    const { counter::count() }
}

fn main() {
    counter::add();
    println!("{}", first_count().0);
}
