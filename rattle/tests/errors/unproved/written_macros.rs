// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Where a macro writes a macro, unsafe code that its caller passed on counts where that stands.

macro_rules! make {
    ($name:ident ($($pattern:tt)*) $($body:tt)*) => {
        macro_rules! $name { ($($pattern)*) => { $($body)* } }
    };
}

struct Pointer(*const u8);

make!(sends () unsafe impl Send for Pointer {});
make!(exports () #[unsafe(no_mangle)] extern "C" fn exported() {});
make!(reads ($it:expr) unsafe { *$it });
make!(takes (unsafe) fn plain() {});

#[allow(unproved_code)]
mod inner {
    make!(permitted () unsafe fn written() {});
    permitted!();
}

sends!();
exports!();
takes!(unsafe);

fn first(pointer: *const u8) -> u8 {
    reads!(pointer)
}
