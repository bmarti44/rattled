// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

trait Named {
    fn name(&self) -> String;
}

trait Every {}

impl<T: ?Sized> Every for T {}

trait Shown: Named + Every + std::fmt::Debug {
    fn show(&self) {}
}

impl Named for str {
    fn name(&self) -> String {
        "text".into()
    }
}

impl Shown for str {}

// Text has one, but not a slice.
impl Shown for [u8] {}

fn main() {}
