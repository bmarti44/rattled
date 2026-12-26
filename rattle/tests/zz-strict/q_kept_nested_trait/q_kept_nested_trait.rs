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
impl<I: It> Go<<I::J as It>::I, Out<'static>> for Two<I, Kept<<I::J as It>::I>> { fn go(&self, x: <I::J as It>::I) -> Out<'static> { Box::new(x) } fn make(x: <I::J as It>::I) -> Out<'static> { Box::new(x) } }
