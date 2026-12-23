// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Its macros give this crate's constants, which the crate `right` has under the same names.

pub const NAME: &str = "a";
pub const RATE: f64 = 1.5;

#[macro_export]
macro_rules! left_name {
    () => { $crate::NAME };
}

#[macro_export]
macro_rules! left_rate {
    () => { $crate::RATE };
}
