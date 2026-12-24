// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

mod recursion;

use std::thread;

fn main() {
    println!("{:?}", thread::spawn(|| recursion::descend(&0)).join());
}
