// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait It { type I; }
pub struct Rot<'a, A: It, B: It, C: It, D: It>(pub &'a A::I, pub Option<Box<Rot<'a, B, C, D, A>>>);
pub struct X1; pub struct X2; pub struct X3; pub struct X4;
