// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! In a body, a macro that another macro wrote is there for all calls in the same expansion, whoever wrote
//! those.

macro_rules! make {
    ($name:ident, $value:expr) => {
        macro_rules! helper {
            () => {
                $value
            };
        }
        fn $name() -> u8 {
            helper!()
        }
    };
}
fn helpers_of_two_calls() -> u8 {
    make!(a, 1);
    make!(b, 2);
    a() * 10 + b()
}

macro_rules! helper {
    () => {
        9
    };
}
fn helper_over_an_older_one() -> u8 {
    make!(a, 3);
    a()
}

macro_rules! by_rule {
    (@go $name:ident) => {
        fn $name() -> u8 {
            helper!()
        }
    };
    ($name:ident) => {
        macro_rules! helper {
            () => {
                4
            };
        }
        by_rule!(@go $name);
    };
}
fn its_own_rule() -> u8 {
    by_rule!(a);
    a()
}

struct Value;
macro_rules! method {
    ($name:ident) => {
        macro_rules! helper {
            () => {
                5
            };
        }
        impl Value {
            fn $name(&self) -> u8 {
                helper!()
            }
        }
    };
}
fn in_methods() -> u8 {
    method!(first);
    method!(second);
    Value.first() + Value.second()
}

macro_rules! with_helper {
    ($name:ident, $value:expr) => {
        macro_rules! helper {
            () => {
                6
            };
        }
        let $name = $value;
    };
}
fn passed_by_the_caller() -> u8 {
    with_helper!(a, helper!());
    a
}

macro_rules! define {
    ($name:ident) => {
        macro_rules! $name {
            () => {
                7
            };
        }
    };
}
fn around_a_block() -> u8 {
    {
        define!(helper);
    }
    helper!()
}
fn a_new_name() -> u8 {
    define!(newer);
    newer!()
}
pub fn check() {
    assert_eq!(helpers_of_two_calls(), 12);
    assert_eq!((helper_over_an_older_one(), its_own_rule()), (3, 4));
    assert_eq!((in_methods(), passed_by_the_caller()), (10, 6));
    assert_eq!((around_a_block(), a_new_name()), (9, 7));
}
