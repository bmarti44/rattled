// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! `cfg_select!` writes what follows the first condition that holds.

cfg_select! {
    windows => {
        fn host() -> &'static str { missing() }
    }
    unix => {
        use std::cmp::max;

        fn host() -> &'static str { "unix" }

        fn largest(a: u8, b: u8) -> u8 {
            max(a, b)
        }
    }
    _ => { compile_error!("neither"); }
}

cfg_select! {
    all(unix, not(feature = "loud")) => { const LEVEL: u8 = missing; }
    _ => { const LEVEL: u8 = 2; }
}

macro_rules! width {
    ($small:expr, $large:expr) => {
        cfg_select! { target_pointer_width = "64" => $large, _ => $small }
    };
}

fn main() {
    assert_eq!((host(), largest(1, 2), LEVEL), ("unix", 2, 2));

    let size = cfg_select! {
        target_pointer_width = "16" => 2,
        any(target_pointer_width = "32") => { missing() },
        target_pointer_width = "64" => { { let half = 4; half * 2 } }
        _ => 0,
    };
    assert_eq!(size, 8);
    assert_eq!(width!(1, 2) + 1, 3);
    assert_eq!(cfg_select! { false => missing(), true => { 4 } unix => 5 }, 4);
    assert_eq!(cfg_select! { false => { missing() } _ => 6 }, 6);

    cfg_select! {
        feature = "loud" => {
            let named = LEVEL + 1;
            assert_eq!(named, 3);
        }
        _ => {}
    }
}
