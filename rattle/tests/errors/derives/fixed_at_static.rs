// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! The derived impl asks for `Cow<'static, str>: Clone`. Unlike Rust, that then has to do for the other field.

use std::borrow::Cow;

#[derive(Clone)]
struct Texts<'a, T: Iterator<Item = Cow<'static, str>>>(T, Option<T::Item>, Cow<'a, str>);
