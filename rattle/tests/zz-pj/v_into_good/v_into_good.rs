// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#![allow(unproved_code)]
pub fn go<'a, S: Into<std::borrow::Cow<'a, str>>>(s: S) -> usize { s.into().len() } pub fn f(x: &str) -> usize { go(x) + go(String::new()) }
