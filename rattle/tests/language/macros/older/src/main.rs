// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! What a macro writes sees that macro's own `macro_rules!` and imports, even over older ones.

mod bodies;

macro_rules! one {
    () => {
        1
    };
}

macro_rules! call_one {
    () => {
        one!()
    };
}

macro_rules! three {
    ($($passed:tt)*) => {
        3
    };
}
pub(crate) use three;

macro_rules! define {
    ($name:ident) => {
        const EARLIER: u8 = one!();
        macro_rules! one {
            () => {
                2
            };
        }
        macro_rules! concat {
            () => {
                20
            };
        }
        macro_rules! fresh {
            () => {
                30
            };
        }
        const LATER: u8 = one!() + call_one!() + concat!();
        mod inner {
            use crate::three as assert;
            use crate::three as three_again;
            pub const THREE: u8 = assert!(false) + three_again!();
        }
        mod $name {
            pub const TWO: u8 = one!();
        }
    };
}

const BEFORE: u8 = one!();

define!(passed);

// Nobody wrote these but this file.
macro_rules! two {
    () => {
        0
    };
}
macro_rules! two {
    () => {
        2
    };
}
macro_rules! concat {
    () => {
        40
    };
}

mod imports {
    use crate::three as assert;
    pub const THREE: u8 = assert!(false);
}

macro_rules! define_here {
    ($name:ident) => {
        macro_rules! one {
            () => {
                5
            };
        }
        macro_rules! fresh_here {
            () => {
                6
            };
        }
        let $name = one!();
    };
}

fn in_a_body() -> u8 {
    let before = two!();
    define_here!(inside);
    before + inside + fresh_here!()
}

fn main() {
    assert_eq!((BEFORE, EARLIER, LATER), (1, 1, 24));
    assert_eq!((passed::TWO, inner::THREE, fresh!()), (2, 6, 30));
    assert_eq!((two!(), concat!(), imports::THREE), (2, 40, 3));
    assert_eq!(in_a_body(), 13);
    bodies::check();
}
