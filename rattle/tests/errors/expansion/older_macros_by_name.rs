// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A macro can't hide an older one from later calls even if the caller passes in its name or all of it.

macro_rules! steal {
    ($name:ident ! $rest:tt) => {
        macro_rules! $name {
            ($passed:tt) => {
                ()
            };
        }
    };
}

const fn stolen() {
    steal!(assert!(true));
    assert!(false)
}

fn stolen_when_it_runs() {
    steal!(assert!(true));
    assert!(false)
}

macro_rules! one {
    () => {
        1
    };
}

steal!(one!(true));

fn after() {
    one!(false)
}

macro_rules! same {
    ($($all:tt)*) => {
        $($all)*
    };
}

fn passed_as_a_whole() {
    same! {
        macro_rules! one {
            ($passed:tt) => {
                ()
            };
        }
    }
    one!(false)
}
