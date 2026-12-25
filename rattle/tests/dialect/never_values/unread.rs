// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Naming a place doesn't read it, and neither does an arm with only `_`. So the program goes on, as in Rust, though the
// place holds a value that can't be.

#![allow(unproved_code)]
#![allow(irrefutable_let_patterns, unknown_lints, unreachable_patterns, unused)]

macro_rules! passes {
    ($place:expr, $pattern:pat) => {
        match $place {
            $pattern => print!(" macro"),
        }
    };
}

fn is_true() -> bool {
    true
}

unsafe fn unread(place: *const !) {
    unsafe {
        match *place {
            _ => print!("one"),
        }
        match *place {
            _ | _ => print!(" match"),
        }
        match *place {
            (_ | (_ | _)) => print!(" nested"),
        }
        let (_ | _) = *place;
        print!(" let");
        if let _ | _ = *place {
            print!(" if let");
        }
        passes!(*place, _ | _);
        match *place {
            _ if is_true() => print!(" guard"),
            x => {}
        }
        match *place {
            _ | _ if is_true() => print!(" choice"),
            _ if is_true() => {}
            _x => {}
        }
    }
}

fn main() {
    unsafe { unread((&0u8 as *const u8).cast()) };
    println!();
}
