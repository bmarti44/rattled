// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! The type of a closure or an `async` block depends on the generic parameters around it, even if only a
//! variable that is never assigned names one. So no constant can use it.

use std::marker::PhantomData;

const fn measure<F>() -> (usize, PhantomData<F>) {
    (size_of::<F>(), PhantomData)
}

fn compare<F>(_value: &F, measured: &(usize, PhantomData<F>)) {
    assert!(measured.0 == size_of::<F>());
}

fn of_a_closure<T: 'static>(value: T) {
    compare(&move || drop(value), &const { measure() });
}

fn of_a_block<T: 'static>() {
    let future = async {
        let _unassigned: T;
        std::future::ready(()).await;
    };
    compare(&future, &const { measure() });
}

fn two_of_a_kind<F>(_value: &F, both: [Vec<F>; 2]) -> [Vec<F>; 2] {
    both
}

fn repeated<T: 'static>(value: T) {
    let hook = move || drop(value);
    two_of_a_kind(&hook, [const { Vec::with_capacity(1) }; 2]);
}

fn inside_a_closure<T: 'static>() {
    let run = || {
        let future = async {
            let _unassigned: T;
            std::future::ready(()).await;
        };
        compare(&future, &const { measure() });
    };
    run();
}

fn with_a_length<const N: usize>() {
    let future = async {
        let _unassigned: [u8; N];
        std::future::ready(()).await;
    };
    compare(&future, &const { measure() });
}

fn main() {}
