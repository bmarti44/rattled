// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! An import doesn't bring a `macro_rules!` that is defined after it, only the function, the type or the module
//! of that name. So a call means what another import brings.

mod others {
    macro_rules! m {
        () => {
            2
        };
    }
    pub(crate) use m;

    pub fn function() -> u32 {
        30
    }
    pub struct Unit;
    pub mod module {
        pub const VALUE: u32 = 400;
    }
    pub mod inner {
        pub fn by_two_globs() -> u32 {
            5000
        }
    }
}

mod of_a_function {
    pub use super::others::*;
    pub(crate) use function as m;

    pub fn sum() -> u32 {
        m!() + m()
    }
}

mod of_a_type {
    pub use super::others::*;
    pub(crate) use Unit as m;

    pub fn sum() -> u32 {
        let m = m;
        m!()
    }
}

mod of_a_module {
    pub use super::others::*;
    pub(crate) use module as m;

    pub fn sum() -> u32 {
        m!() + m::VALUE
    }
}

mod before_its_globs {
    use by_two_globs as m;
    use inner::*;
    use super::others::*;

    pub fn sum() -> u32 {
        m!() + m()
    }
}

mod after_its_globs {
    use super::others::*;
    use inner::*;
    use by_two_globs as m;

    pub fn sum() -> u32 {
        m!() + m()
    }
}

mod of_an_exported_one {
    use crate::exported as m;

    pub fn sum() -> u32 {
        m!()
    }
}

fn in_a_block() -> u32 {
    use others::*;
    {
        use function as m;
        m!() + m()
    }
}

macro_rules! function {
    () => {
        1
    };
}
macro_rules! Unit {
    () => {
        1
    };
}
macro_rules! module {
    () => {
        1
    };
}

macro_rules! by_two_globs {
    () => {
        1
    };
}
#[macro_export]
macro_rules! exported {
    () => {
        6
    };
}

mod after_the_macros {
    pub use super::others::*;
    pub(crate) use function as m;

    pub fn sum() -> u32 {
        m!() + m()
    }
}

fn main() {
    assert_eq!((of_a_function::sum(), of_a_function::m!()), (32, 2));
    assert_eq!((of_a_type::sum(), of_a_module::sum()), (2, 402));
    assert_eq!((in_a_block(), after_the_macros::sum()), (32, 31));
    assert_eq!((before_its_globs::sum(), after_its_globs::sum()), (5002, 5002));
    assert_eq!((by_two_globs!(), of_an_exported_one::sum()), (1, 6));
    assert_eq!(function!() + Unit!() + module!(), 3);
}
