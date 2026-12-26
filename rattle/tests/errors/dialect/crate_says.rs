// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A crate says another name or type than the build. The tests name each crate `app`.

#![crate_name = "app"]
#![crate_name = "other"]
#![crate_name]
#![crate_type = "lib"]
#![crate_type = "bin"]
#![crate_type = "cdylib"]
#![crate_type(lib)]

#[crate_type = "lib"]
mod inner {}
