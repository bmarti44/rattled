// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! What a dependency makes ambiguous is refused, and doesn't silently mean something else.

use low::Make;

fn name() -> &'static str {
    "outer"
}

fn through_a_glob() -> &'static str {
    use low::both::*;
    name()
}

fn through_two_crates() -> &'static str {
    use high::both::*;
    name()
}

fn by_a_path() -> &'static str {
    low::both::name()
}

fn unhidden() -> &'static str {
    use low::both::*;
    only_first()
}

/// A dependency's private type gives `i32` a second impl, which no path leads to.
fn made() -> i32 {
    i32::make(Default::default())
}
