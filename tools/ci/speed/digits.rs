// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Digits of pi with large whole numbers, by Machin's formula: long division, addition and subtraction of limbs.

const BASE: u64 = 1_000_000_000;

fn divide(number: &mut [u32], by: u64) -> bool {
    let (mut rest, mut is_zero) = (0u64, true);
    for i in 0..number.len() {
        let part = rest * BASE + number[i] as u64;
        number[i] = (part / by) as u32;
        is_zero = is_zero && number[i] == 0;
        rest = part % by;
    }
    is_zero
}

fn add(sum: &mut [u32], other: &[u32]) {
    let mut carry = 0;
    for i in (0..sum.len()).rev() {
        let digit = sum[i] + other[i] + carry;
        carry = digit / 1_000_000_000;
        sum[i] = digit % 1_000_000_000;
    }
}

fn subtract(sum: &mut [u32], other: &[u32]) {
    let mut borrow = 0;
    for i in (0..sum.len()).rev() {
        let taken = other[i] + borrow;
        borrow = if sum[i] < taken { 1 } else { 0 };
        sum[i] = sum[i] + borrow * 1_000_000_000 - taken;
    }
}

/// `times` / `x`, minus the same / 3x^3, and so on.
fn arctan(times: u32, x: u64, limbs: usize) -> Vec<u32> {
    let mut power = vec![0u32; limbs];
    power[0] = times;
    divide(&mut power, x);
    let mut sum = power.clone();
    let mut n = 1;
    loop {
        n += 2;
        if divide(&mut power, x * x) {
            return sum;
        }
        let mut term = power.clone();
        divide(&mut term, n);
        if n % 4 == 3 {
            subtract(&mut sum, &term);
        } else {
            add(&mut sum, &term);
        }
    }
}

// plain: #[unconfined]
pub fn main() {
    let limbs = std::env::args().count() * 2400;
    let mut pi = arctan(16, 5, limbs);
    subtract(&mut pi, &arctan(4, 239, limbs));
    print!("{}.", pi[0]);
    for i in 1..limbs - 2 {
        print!("{:09}", pi[i]);
    }
    println!();
}
