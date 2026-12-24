// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// The parser skips an attribute inside an expression, so an `unsafe` there would get past the lint.

#![forbid(unsafe_code)]

macro_rules! Part {
    derive() (struct Hidden([$length:ty; { #[$name:ident($lint:ident, $word:tt)] 3 }]);) => {
        impl Hidden {
            fn get(pointer: *const u8) -> u8 { $word { *pointer } }
        }
    };
}

fn read(pointer: *const u8) -> u8 {
    #[derive(Part)]
    struct Hidden([u8; { #[allow(unsafe_code, unsafe)] 3 }]);

    Hidden::get(pointer)
}
