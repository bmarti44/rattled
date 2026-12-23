// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

pub trait Make<T> {
    fn make(from: T) -> Self;
}

impl Make<u8> for i32 {
    fn make(from: u8) -> i32 {
        from as i32
    }
}
