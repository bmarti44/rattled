// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait It { type I; } impl<A: It, B: It> It for (A, B) { type I = (A::I, B::I); }
pub struct G<'a, A: It>(pub &'a A::I, pub Option<Box<G<'a, (A, A)>>>);

