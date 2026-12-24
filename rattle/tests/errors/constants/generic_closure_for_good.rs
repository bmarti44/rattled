// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A borrow whose type names a closure or an `async` block of a generic function lasts no longer than a
//! variable, since no static can have that type.

fn is_set<F>(_value: F, slot: &'static Option<F>) -> bool {
    slot.is_some()
}

fn borrowed_for_good<T: 'static>() -> bool {
    let future = async {
        let _unassigned: T;
        std::future::ready(()).await;
    };
    is_set(future, &None)
}

fn beside_a_closure<T: 'static>() -> bool {
    is_set(|| 1, &None)
}

fn main() {}
