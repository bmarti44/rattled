// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait Next { type I; type To<X>: Next; }
pub struct G<'a, A: Next>(pub &'a A::I, pub Option<Box<G<'a, A::To<(A, A)>>>>);

