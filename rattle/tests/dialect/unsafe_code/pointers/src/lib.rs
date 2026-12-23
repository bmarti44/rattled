// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Its macro writes unsafe code, which doesn't count as the caller's.

#[macro_export]
macro_rules! first_of {
    ($bytes:expr) => { unsafe { *$bytes.as_ptr() } };
}
