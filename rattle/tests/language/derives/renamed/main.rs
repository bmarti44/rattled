// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A derive's path that leads to one of the library's derivable traits derives that, whatever its name.

mod by_name {
    use std::clone::Clone as Debug;

    #[derive(Debug)]
    pub struct Named(pub u8);
}

mod by_path {
    pub mod traits {
        pub use std::cmp::PartialEq as Debug;
    }

    #[derive(traits::Debug)]
    pub struct Reached(pub u8);
}

mod both {
    use std::clone::Clone as Debug;

    #[derive(Debug, std::fmt::Debug)]
    pub struct Both(pub u8);
}

fn main() {
    assert!(by_name::Named(1).clone().0 == 1);
    assert!(by_path::Reached(1) == by_path::Reached(1));
    assert!(by_path::Reached(1) != by_path::Reached(2));
    assert!(format!("{:?}", both::Both(3).clone()) == "Both(3)");
}
