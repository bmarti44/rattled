// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A macro that another macro writes can hide an older one only from the calls that it writes too.

macro_rules! one {
    () => {
        1
    };
}

macro_rules! define {
    () => {
        macro_rules! one {
            () => {
                2
            };
        }
        macro_rules! concat {
            () => {
                3
            };
        }
        macro_rules! fresh {
            () => {
                4
            };
        }
        const INSIDE: u8 = one!() + concat!();
    };
}

const BEFORE: u8 = one!();

define!();

fn after() -> u8 {
    one!()
}

fn of_the_prelude() -> u8 {
    concat!()
}

fn new() -> u8 {
    fresh!()
}
