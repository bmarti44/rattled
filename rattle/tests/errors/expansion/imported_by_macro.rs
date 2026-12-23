// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A macro can't import another one under a name of the prelude, except in a module of its own.

macro_rules! mine {
    ($($passed:tt)*) => {
        1
    };
}
pub(crate) use mine;

macro_rules! import {
    () => {
        use crate::mine as assert;
        use crate::mine as fresh;
        mod inner {
            use crate::mine as debug_assert;
            pub const ONE: u8 = debug_assert!(false);
        }
    };
}

import!();

const FRESH: u8 = fresh!() + inner::ONE;
const PASSED: u8 = assert!(false);
