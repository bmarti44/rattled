// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait Fam { type G<A>; }
pub struct Wr<A>(pub A);
pub struct R<'x, Z: Fam, A>(pub &'x Z::G<A>, pub Option<Box<R<'x, Z, Wr<A>>>>);
