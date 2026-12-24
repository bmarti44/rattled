// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! An import can't bring a macro that is defined after it. Rust would import the attribute `test` here, and
//! refuses the other one.

mod others {
    macro_rules! m {
        () => {
            2
        };
    }
    pub(crate) use m;
}

mod of_an_attribute {
    use super::others::*;
    use test as m;

    pub fn call() -> u8 {
        m!()
    }
}

mod of_nothing_else {
    use later as m;

    pub fn call() -> u8 {
        m!()
    }
}

macro_rules! test {
    () => {
        1
    };
}
macro_rules! later {
    () => {
        1
    };
}
