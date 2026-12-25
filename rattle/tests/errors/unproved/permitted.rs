// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Where the permission goes, and what gives none.

#[/* tested by hand */ allow(unproved_code)]
unsafe fn permitted() {}

#[allow(unused, unproved_code, reason = "a test")]
mod inner {
    pub unsafe fn permitted() {}

    #[deny(unproved_code)]
    pub unsafe fn denied() {}
}

struct Cell(u8);

impl Cell {
    #[allow(unproved_code)]
    fn permitted(&self) {
        unsafe { crate::permitted() }
    }

    fn denied(&self) {
        unsafe { crate::inner::permitted() }
    }
}

#[allow(unsafe_code)]
unsafe fn another_lint() {}

#[allow(unsafe_code, reason = "not unproved_code")]
unsafe fn only_in_a_string() {}

#[allow(unsafe_code /* unproved_code */)]
unsafe fn only_in_a_comment() {}

fn in_a_body() {
    #[allow(unproved_code)]
    unsafe {
        permitted()
    }
}

#[cfg_attr(all(), allow(unproved_code))]
unsafe fn on_a_condition() {}

#[allow(unused, unproved_code,)]
unsafe fn before_a_comma() {}

macro_rules! text { ($it:ident) => { "text" }; }

#[allow = text!(unproved_code)]
unsafe fn a_calls_value() {}
