// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! What a dependency makes ambiguous is refused, and doesn't silently mean something else.

use low::Make;

/// A dependency's private type gives `i32` a second impl, which no path leads to.
fn made() -> i32 {
    i32::make(Default::default())
}
