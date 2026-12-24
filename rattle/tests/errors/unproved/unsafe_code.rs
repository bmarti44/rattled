// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// All that `unsafe_code` covers needs a proof or a permission too. Each item has one error.

unsafe fn function(it: u8) -> u8 {
    it
}

fn calls_twice() -> u8 {
    let first = unsafe { function(1) };
    first + unsafe { function(2) }
}

unsafe trait Plain {
    unsafe fn first(&self) -> u8;
}

unsafe impl Plain for u8 {
    unsafe fn first(&self) -> u8 {
        *self
    }
}

unsafe extern "C" {
    fn getpid() -> i32;
}

#[unsafe(no_mangle)]
extern "C" fn exported() {}

static FIRST: u8 = unsafe { *(&7 as *const u8) };

fn prints() {
    println!("{}", unsafe { function(3) });
}

mod inner {
    pub fn reads(pointer: *const u8) -> u8 {
        unsafe { *pointer }
    }

    pub fn reads_again(pointer: *const u8) -> u8 {
        unsafe { *pointer }
    }
}

// The type is none, and what another crate's macro writes doesn't count.
struct Call(unsafe fn(u8) -> u8);

thread_local! {
    static COUNT: u8 = const { 0 };
}
