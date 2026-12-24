// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// A derive can take the type `unsafe fn()` apart too, and write what an attribute holds. So in a body each
// `unsafe` in its type counts.

macro_rules! Split {
    derive() (struct $name:ident($first:tt fn());) => {
        impl $name { fn get(pointer: *const u8) -> u8 { $first { *pointer } } }
    };
    derive() (struct $name:ident;) => { impl $name { fn get(pointer: *const u8) -> *const u8 { pointer } } };
}

#[macro_derive(attributes(code))]
macro_rules! Coded {
    derive() (struct $name:ident(#[code($code:expr)] $ty:ty);) => { impl $name { fn get() -> u8 { $code } } };
    derive() (#[code($code:expr)] struct $name:ident;) => { impl $name { fn get() -> u8 { $code } } };
    derive() (enum $name:ident { #[code($code:expr)] Only }) => { impl $name { fn get() -> u8 { $code } } };
}

type Function = unsafe fn();

#[forbid(unsafe_code)]
mod strict {
    pub fn refused(pointer: *const u8) -> u8 {
        #[derive(Split)]
        struct Holder(unsafe fn());
        Holder::get(pointer)
    }

    pub fn once() -> usize {
        #[derive(Clone, Copy)]
        struct Holder([u8; unsafe { 3 }]);
        #[derive(Clone, Copy)]
        #[unsafe(no_mangle)]
        struct Marked;
        #[derive(Clone, Copy)]
        struct Cell(#[deny(unsafe_code)] u8);
        3
    }

    pub fn in_attributes() -> [u8; 3] {
        #[derive(Coded)]
        struct OnField(#[code(unsafe { *(&3 as *const u8) })] u8);
        #[derive(Coded)]
        #[code(unsafe { *(&3 as *const u8) })]
        struct OnType;
        #[derive(Coded)]
        enum OnVariant {
            #[code(unsafe { *(&3 as *const u8) })]
            Only,
        }
        [OnField::get(), OnType::get(), OnVariant::get()]
    }

    pub fn harmless(function: super::Function) {
        #[derive(Clone, Copy)]
        struct Holder(super::Function);
        struct Plain(unsafe fn());
    }
}

mod inner {
    #[deny(unsafe_code)]
    pub fn refused(pointer: *const u8) -> u8 {
        #[derive(Split)]
        struct Holder(unsafe fn());
        Holder::get(pointer)
    }

    pub fn allowed(pointer: *const u8) -> u8 {
        #[derive(Split)]
        struct Holder(unsafe fn());
        Holder::get(pointer)
    }
}
