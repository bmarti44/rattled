// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! `gen` is a name in 2021, but here another one than `r#gen`, so a file can't have both.

struct Source;

impl Source {
    fn r#gen(&self) {}
}

fn method(source: Source) {
    source.gen();
}
