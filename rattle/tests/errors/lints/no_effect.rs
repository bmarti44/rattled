// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Inside a body, a `deny` or `forbid` would do nothing, unless it is on a member of an item there.

fn has_item() {
    #[deny(unsafe_code)]
    fn first(pointer: *const u8) -> u8 {
        unsafe { *pointer }
    }
}

fn starts_with_it(pointer: *const u8) -> u8 {
    #![forbid(unsafe_code)]
    unsafe { *pointer }
}

fn has_statements(pointer: *const u8, number: u8) -> u8 {
    #[deny(unused, unsafe_code)]
    let it = unsafe { *pointer };
    #[forbid(unsafe_code, reason = "it is a block")]
    {
        unsafe { *pointer };
    }
    #[deny(unsafe_code)]
    drop(unsafe { *pointer });
    match number {
        #[deny(unsafe_code)]
        0 => unsafe { *pointer },
        _ => it,
    }
}

const FIRST: u8 = {
    #[deny(unsafe_code)]
    let it = unsafe { *(&7 as *const u8) };
    it
};

struct Cell {
    #[deny(unsafe_code)]
    it: u8,
}

macro_rules! first {
    ($pointer:expr) => {{
        #[cfg_attr(all(), deny(unsafe_code))]
        let it = *$pointer;
        it
    }};
}

fn has_members() {
    struct Own;

    impl Own {
        #[deny(unsafe_code)]
        fn first(pointer: *const u8) -> u8 {
            unsafe { *pointer }
        }
    }
}

// These say nothing of that lint, or allow it.
fn others(pointer: *const u8) -> u8 {
    // #[deny(unsafe_code)]
    #[deny(unused_variables)]
    let text = "#[deny(unsafe_code)]";
    #[allow(unsafe_code)]
    unsafe { *pointer }
}

fn has_brackets() {
    #[deny(reason = "]", unsafe_code)]
    let _first = 1;
    #[deny(/* ] */ unsafe_code)]
    let _second = 2;
}
