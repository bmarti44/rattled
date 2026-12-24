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
}

fn refused(pointer: *const u8) -> u8 {
    #[derive(Split)]
    struct Holder(unsafe fn());
    Holder::get(pointer)
}

fn in_attribute() -> u8 {
    #[derive(Coded)]
    struct Holder(#[code(unsafe { *(&3 as *const u8) })] u8);
    Holder::get()
}

#[allow(unproved_code)]
fn permitted(pointer: *const u8) -> u8 {
    #[derive(Split)]
    struct Holder(unsafe fn());
    Holder::get(pointer)
}

fn harmless(pointer: *const u8) -> *const u8 {
    #[derive(Split)]
    struct Holder;
    Holder::get(pointer)
}
