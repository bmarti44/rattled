// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// A name in a string or a comment sets no lint, and each lint has a level of its own.

#[deny(unsafe_code)]
mod strict {
    #[allow(unproved_code, reason = "not unsafe_code")]
    pub unsafe fn refused() {}

    #[allow(unproved_code /* unsafe_code */)]
    pub unsafe fn refused_too() {}

    #[allow(unproved_code, unsafe_code)]
    pub unsafe fn lifted() {}
}

struct Documented {
    #[doc = "We deny unsafe_code."]
    first: u8,
    #[doc = "We deny unsafe_code [1], and forbid unproved_code."]
    second: u8,
}

// This crate has a proof, so its code is no error here.
#[forbid(unproved_code)]
mod proved {
    pub unsafe fn kept() {}

    #[allow(unproved_code)]
    pub unsafe fn lifted() {}
}
