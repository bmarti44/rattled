// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Only an `allow` with the lint's name by itself permits code that nothing proves. The errors about that code come
// once there is none of these. What does permit it is in permitted.rs.

#[warn(unproved_code)]
unsafe fn warned() {}

#[expect(unproved_code)]
unsafe fn expected() {}

#[allow(clippy::unproved_code)]
unsafe fn in_a_path() {}

#[allow(unused(unproved_code))]
unsafe fn in_a_list() {}

#[allow(unused = unproved_code)]
unsafe fn a_value() {}

#[cfg_attr(all(), warn(unproved_code))]
unsafe fn on_a_condition() {}

mod inner {
    #![warn(unused, unproved_code)]

    pub unsafe fn warned() {}
}

// `warn` still allows the other lint's code.
#[deny(unsafe_code)]
mod strict {
    #[warn(unsafe_code, unproved_code)]
    pub fn warned() {
        unsafe {}
    }
}

// Nothing has replaced this call yet when the lint reads the attribute. In permitted.rs that comes first.
fn in_a_body() {
    struct Cell;

    impl Cell {
        #[allow = concat!(unproved_code)]
        unsafe fn a_calls_value() {}
    }
}
