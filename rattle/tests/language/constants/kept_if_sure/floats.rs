// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A raw pointer in a function doesn't get a borrowed value computed that may be a NaN. No constant can hold
//! one that was computed.

const ZERO: f64 = 0.0;

fn main() {
    let byte = 1u8;
    let _pointer = &raw const byte;
    let quotient = &(ZERO / ZERO);
    let difference = &(f64::INFINITY - f64::INFINITY);
    let narrow = &(f64::NAN as f32);
    assert!(quotient.is_nan() && difference.is_nan() && narrow.is_nan());

    let wrapped = &(300u16 as u8);
    let is_less = &(ZERO < 1.0);
    assert!(*wrapped == 44 && *is_less);
}
