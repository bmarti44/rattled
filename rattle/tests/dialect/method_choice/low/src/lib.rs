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

pub mod first {
    pub fn name() -> &'static str {
        "first"
    }

    pub fn only_first() -> &'static str {
        "only first"
    }
}

pub mod second {
    pub fn name() -> &'static str {
        "second"
    }
}

/// `name` is ambiguous here.
pub mod both {
    pub use crate::first::*;
    pub use crate::second::*;
}
