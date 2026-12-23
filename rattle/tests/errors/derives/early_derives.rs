// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! In Rust, a derive sees only its own attribute and those before it, so `clone` would call the fields'.

#[derive(Clone)]
#[derive(Copy)]
struct Cloned(u8);

#[derive(PartialEq, Eq)]
#[derive(std::cmp::PartialOrd)]
#[derive(Ord)]
struct Ordered(u8);

#[derive(Copy)]
#[derive(Clone, PartialEq, Eq, Ord)]
#[derive(PartialOrd)]
struct Late(u8);

#[derive(Copy, Clone, PartialEq, PartialOrd, Eq, Ord)]
struct Together(u8);
