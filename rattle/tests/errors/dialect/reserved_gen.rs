// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! `gen` is a keyword, as in the edition of 2024.

struct Source;

impl Source {
    fn r#gen(&self) {}
}

fn plain() {
    let gen = 1;
}

fn method(source: Source) {
    source.gen();
}
