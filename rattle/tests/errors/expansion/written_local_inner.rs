// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! In Rust, `helper!` in the new macro is of the crate that has `define!`, and here it would be of this one.

macro_rules! define {
    () => {
        #[macro_export(local_inner_macros)]
        macro_rules! defined {
            () => {
                helper!()
            };
        }
    };
}

define!();
