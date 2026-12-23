// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! The library's constants whose types have an invariant. Its own theorem doesn't say that an impl's constant keeps
//! that. Only a proof of code that uses it does.

use std::num::NonZero;
use std::time::Duration;

macro_rules! constants {
    ($($name:ident: $ty:ty = $($constant:ident)*;)*) => {$(
        pub fn $name() -> [$ty; 2] {
            [$(<$ty>::$constant),*]
        }
    )*};
}

constants! {
    duration: Duration = ZERO MAX;
    u8: NonZero<u8> = MIN MAX;
    u16: NonZero<u16> = MIN MAX;
    u32: NonZero<u32> = MIN MAX;
    u64: NonZero<u64> = MIN MAX;
    u128: NonZero<u128> = MIN MAX;
    usize: NonZero<usize> = MIN MAX;
    i8: NonZero<i8> = MIN MAX;
    i16: NonZero<i16> = MIN MAX;
    i32: NonZero<i32> = MIN MAX;
    i64: NonZero<i64> = MIN MAX;
    i128: NonZero<i128> = MIN MAX;
    isize: NonZero<isize> = MIN MAX;
}
