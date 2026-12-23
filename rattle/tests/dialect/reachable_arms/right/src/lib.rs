// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Its macros give this crate's constants, which the crate `left` has under the same names.

pub const NAME: &str = "b";
pub const RATE: f64 = 2.5;

#[macro_export]
macro_rules! right_name {
    () => { $crate::NAME };
}

#[macro_export]
macro_rules! right_rate {
    () => { $crate::RATE };
}
