// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

#[forbid(unproved_code)]
mod strict {
    #[allow(unproved_code)]
    pub unsafe fn lifted() {}
}

mod inner {
    #![forbid(unproved_code)]
    #![allow(unproved_code)]
}

fn in_a_body() {
    #[deny(unproved_code)]
    let _it = 1;
}
