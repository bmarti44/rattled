// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! An associated constant can't use a closure or an `async` block of a generic impl or trait. It would be
//! computed as if each type parameter had no size.

struct Of<T>(T);

impl<T: 'static> Of<T> {
    const SIZE: usize = size_of_val(&async {
        let _unassigned: T;
        std::future::ready(()).await;
    });
}

trait Hooked {
    const HOOK: &'static dyn Fn(u8) -> u8;
}

impl<T: 'static> Hooked for Of<T> {
    const HOOK: &'static dyn Fn(u8) -> u8 = &|it| it + 1;
}

trait Measured: Sized + 'static {
    const SIZE: usize = size_of_val(&async {
        let _unassigned: Self;
        std::future::ready(()).await;
    });
}

impl Measured for [u64; 30] {}

fn main() {}
