// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A file has to be there, inside the folder of the crate's root, and its path in the source.

const MISSING: &[u8] = include_bytes!("no_such_file.bin");
const OUTSIDE: &[u8] = include_bytes!("../BUILD.bazel");
const JOINED: &[u8] = include_bytes!(concat!("included", "_bytes.rs"));
