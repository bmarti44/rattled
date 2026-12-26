// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
use std::cell::Cell;
use std::fmt::Debug;
pub trait It { type I: Debug; type J: It; type G<'x>: Debug where Self: 'x; }
pub type Out<'a> = Box<dyn Debug + 'a>;
pub struct Kept<T: 'static>(pub T);
pub struct Items<I: It>(pub I) where I::I: 'static;
pub struct Two<A, B>(pub A, pub B);
pub trait Go<X, R> { fn go(&self, x: X) -> R; fn make(x: X) -> R; }
pub fn f<I: It>(_: Option<Kept<I::I>>, x: I::I) -> Out<'static> { let g = |x: I::I| -> Out<'static> { Box::new(x) }; g(x) }
