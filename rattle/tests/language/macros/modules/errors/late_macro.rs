// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A macro in the module's file writes a newer `version!`.

macro_rules! version {
    () => {
        1
    };
}

macro_rules! pass {
    ($($passed:item)*) => {
        $($passed)*
    };
}

pass! {
    const BEFORE: u8 = version!();
    #[macro_use]
    mod writer;
    const AFTER: u8 = version!();
}
