// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait F { type Of; type Next: F; }
pub struct G<'a, A: F>(pub &'a A::Of, pub Option<Box<G<'a, A::Next>>>);
