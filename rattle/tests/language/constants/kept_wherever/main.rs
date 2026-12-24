// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A function that makes a raw pointer keeps each constant that it borrows, however the pointer is made.

#![allow(unproved_code)]

use std::hint::black_box;
use std::ptr::{self, NonNull};
use std::sync::atomic::{AtomicPtr, Ordering};

type Pair = (u32, u32);

const PAIR: Pair = (5, 6);
const PAIRS: [Pair; 2] = [(1, 2), (3, 4)];
const NUMBER: u32 = 77;

struct Keeper {
    at: *const Pair,
}

struct Of<const N: u32>;

impl<const N: u32> Of<N> {
    const VALUE: u32 = N;
}

static KEPT: AtomicPtr<Pair> = AtomicPtr::new(ptr::null_mut());

fn address(it: &Pair) -> usize {
    ptr::from_ref(it) as usize
}

#[inline(never)]
fn overwrite() -> u64 {
    black_box(&[u64::MAX >> 8; 64]).iter().sum()
}

#[inline(never)]
fn variable() -> *const Pair {
    let borrowed = &PAIR;
    borrowed
}

#[inline(never)]
fn field() -> *const u32 {
    let borrowed = &PAIR.1;
    borrowed
}

#[inline(never)]
fn element() -> *const Pair {
    let borrowed = &PAIRS[1];
    borrowed
}

#[inline(never)]
fn in_a_struct() -> Keeper {
    let borrowed = &PAIR;
    Keeper { at: borrowed }
}

#[inline(never)]
fn not_null() -> NonNull<Pair> {
    let borrowed = &PAIR;
    borrowed.into()
}

#[inline(never)]
fn elsewhere() {
    let borrowed = &(PAIR.0, 9);
    KEPT.store(address(borrowed) as *mut Pair, Ordering::Relaxed);
}

#[inline(never)]
fn operator() -> *const u32 {
    &(NUMBER + 1)
}

#[inline(never)]
fn operator_in_a_variable() -> *const i8 {
    let borrowed = &(-7 % 4);
    borrowed
}

#[inline(never)]
fn cast() -> *const u32 {
    let borrowed = &(b'a' as u32);
    borrowed
}

#[inline(never)]
fn of_an_impl() -> *const u32 {
    let borrowed = &Of::<5>::VALUE;
    borrowed
}

struct Three {
    a: u32,
    b: u32,
    c: u32,
}

const BASE: Three = Three { a: 1, b: 2, c: 3 };

#[inline(never)]
fn update() -> *const Three {
    let borrowed = &Three { a: 10, ..BASE };
    borrowed
}

const STEPS: [fn() -> usize; 2] = [steps, || 1];

/// A constant can hold the function that borrows it.
fn steps() -> usize {
    let table = &STEPS;
    let pointer = ptr::from_ref(table);
    unsafe { (*pointer)[1]() }
}

fn main() {
    let (variable, field, element) = (variable(), field(), element());
    let (keeper, not_null) = (in_a_struct(), not_null());
    let (sum, rest, letter, next) = (operator(), operator_in_a_variable(), cast(), of_an_impl());
    let updated = update();
    elsewhere();
    let kept = KEPT.load(Ordering::Relaxed);
    overwrite();
    unsafe {
        println!("{:?} {} {:?}", *variable, *field, *element);
        println!("{:?} {:?} {:?}", *keeper.at, *not_null.as_ptr(), *kept);
        println!("{} {} {} {}", *sum, *rest, *letter, *next);
        println!("{} {} {}", (*updated).a, (*updated).b, (*updated).c);
    }
    println!("{}", STEPS[0]());
}
