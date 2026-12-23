// Copyright 2026 Open Rattle contributors
// SPDX-License-Identifier: Apache-2.0

//! Rust gives `Default` to tuples of up to twelve fields. If a longer one had it too, a lookup could take an
//! impl that needs it in place of a later method.

fn six() -> (u8, u8, u8, u8, u8, u8) {
    Default::default()
}

fn twelve() -> (u8, u8, u8, u8, u8, u8, u8, u8, u8, u8, u8, u8) {
    Default::default()
}

fn thirteen() -> (u8, u8, u8, u8, u8, u8, u8, u8, u8, u8, u8, u8, u8) {
    Default::default()
}

fn seventeen() -> (u8, u8, u8, u8, u8, u8, u8, u8, u8, u8, u8, u8, u8, u8, u8, u8, u8) {
    Default::default()
}
