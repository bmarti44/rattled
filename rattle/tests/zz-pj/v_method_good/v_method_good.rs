// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub trait Lk { type K; fn get<'a, F: Fn(&'a Self::K) -> bool>(&'a self, f: F) -> bool; } pub struct M<T>(pub T); impl<T> Lk for M<T> { type K = T; fn get<'a, F: Fn(&'a T) -> bool>(&'a self, f: F) -> bool { f(&self.0) } } pub fn f(x: &str) -> bool { M(x).get(|s| s.is_empty()) }
