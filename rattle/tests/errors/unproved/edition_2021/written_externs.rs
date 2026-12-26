// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Where a macro writes a macro, an `extern "C"` block that its caller passed on counts where that stands.

macro_rules! make {
    ($name:ident ($($pattern:tt)*) $($body:tt)*) => {
        macro_rules! $name { ($($pattern)*) => { $($body)* } }
    };
}

make!(called () extern "C" { fn first(); });
make!(uncalled () extern "C" { fn second(); });
make!(defines () extern "C" fn defined() {});

#[allow(unproved_code)]
mod inner {
    make!(permitted () extern "C" { fn third(); });
    permitted!();
}

called!();
defines!();
