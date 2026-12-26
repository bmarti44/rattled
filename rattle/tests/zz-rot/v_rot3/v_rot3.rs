// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait It { type I; }
pub struct Rot<'a, A: It, B: It, C: It>(pub &'a A::I, pub Option<Box<Rot<'a, B, C, A>>>);
