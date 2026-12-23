// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Only the compiler gives a test its second name, by which the harness finds it.

pub fn passes() {}

pub use self::passes as __test_1;
pub use self::passes as __test_io_1;

mod inner {
    pub fn __test_2() {}
}
pub use inner::__test_2;

// Any other name is fine.
pub use self::passes as test_1;

fn main() {
    test_1();
}
