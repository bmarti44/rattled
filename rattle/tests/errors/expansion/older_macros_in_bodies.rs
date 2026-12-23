// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! In a body too, a macro that another macro writes can't hide an older one from the calls around that.

macro_rules! define {
    ($name:ident) => {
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
        let $name = one!() + concat!();
    };
}

fn over_a_local() -> u8 {
    macro_rules! one {
        () => {
            1
        };
    }
    define!(inside);
    inside + one!()
}

fn over_the_prelude() -> u8 {
    define!(inside);
    inside + concat!()
}

fn over_none() -> u8 {
    define!(inside);
    inside + one!() + fresh!()
}
