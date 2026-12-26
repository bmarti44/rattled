// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code, dead_code)]
use std::iter::{Map, Peekable, Filter, Take};
use std::vec::IntoIter;
pub struct Wr<F: Fn(u8) -> u8>(pub F);
pub fn go(mut v: Vec<Wr<fn(u8) -> u8>>, f: fn(u8) -> u8) -> usize { v.push(Wr(f)); v.len() }
