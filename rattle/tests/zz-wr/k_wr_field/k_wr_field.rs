// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub struct Wr<F: Fn(u8) -> u8>(pub F);
pub struct Out { w: Wr<fn(u8) -> u8> }
pub fn go(_: Out) {}
pub fn ret(p: Out) -> Out { p }
pub fn make(f: fn(u8) -> u8) -> Out { Out { w: Wr(f) } }
