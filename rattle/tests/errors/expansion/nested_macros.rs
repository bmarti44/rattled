// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A macro that an inner call writes is hidden from the rest of the outer expansion.

macro_rules! one {
    () => {
        1
    };
}

macro_rules! define {
    () => {
        macro_rules! one {
            () => {
                2
            };
        }
    };
}

macro_rules! outer {
    () => {
        define!();
        const ONE: u8 = one!();
    };
}

outer!();
