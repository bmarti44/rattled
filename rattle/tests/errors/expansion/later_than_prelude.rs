// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! In Rust, these are macros of the prelude. Rattle has none of them, so a call doesn't mean a macro of that
//! name that is defined after it.

fn selected() -> u8 {
    cfg_select! { _ => { 1 } }
}

fn detected() -> bool {
    is_x86_feature_detected!("sse2")
}

fn tried() -> Result<u8, u8> {
    Ok(r#try!(Ok::<u8, u8>(1)))
}

macro_rules! cfg_select {
    ($($passed:tt)*) => {
        2
    };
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

fn after() -> u8 {
    cfg_select! { _ => { 1 } }
}
