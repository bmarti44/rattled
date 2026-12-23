// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! An inner call writes the module, whose file has a newer `version!`.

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
    pass! {
        #[macro_use]
        mod newer;
    }
    const AFTER: u8 = version!();
}
