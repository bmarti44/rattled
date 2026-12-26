// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! In Rust, these are macros of the prelude. Rattle has neither, so a call doesn't mean a macro of that
//! name that is defined after it.

fn detected() -> bool {
    is_x86_feature_detected!("sse2")
}

fn tried() -> Result<u8, u8> {
    Ok(r#try!(Ok::<u8, u8>(1)))
}

macro_rules! is_x86_feature_detected {
    ($($passed:tt)*) => {
        true
    };
}
macro_rules! r#try {
    ($($passed:tt)*) => {
        2
    };
}

fn after() -> bool {
    is_x86_feature_detected!("sse2")
}
