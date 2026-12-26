// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub fn go(_: std::iter::Flatten<Map<IntoIter<u8>, fn(u8) -> Vec<u8>>>) {}
