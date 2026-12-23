// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! What a macro call wrote in another's expansion is hidden from the rest of that too.

macro_rules! define {
    () => {
        macro_rules! one {
            () => {
                2
            };
        }
    };
}

macro_rules! outer {
    ($name:ident) => {
        define!();
        let $name = one!();
    };
}

macro_rules! twice {
    () => {
        macro_rules! one {
            () => {
                3
            };
        }
        macro_rules! one {
            () => {
                4
            };
        }
    };
}

fn nested() -> u8 {
    macro_rules! one {
        () => {
            1
        };
    }
    outer!(it);
    it
}

fn two_from_one_call() -> u8 {
    macro_rules! one {
        () => {
            1
        };
    }
    twice!();
    one!()
}
