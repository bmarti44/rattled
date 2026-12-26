// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A function that makes a raw pointer keeps each constant that it borrows, however the pointer is made. So it does with
//! the calls that Rust keeps.

#![allow(unproved_code)]

use std::cmp::Ordering as Order;
use std::fmt;
use std::hint::black_box;
use std::mem::{align_of, size_of};
use std::ops::RangeInclusive;
use std::ptr::{self, NonNull};
use std::sync::atomic::{AtomicPtr, AtomicUsize, Ordering};
use std::task::{RawWaker, RawWakerVTable, Waker};

type Pair = (u32, u32);

const PAIR: Pair = (5, 6);
const PAIRS: [Pair; 2] = [(1, 2), (3, 4)];
const NUMBER: u32 = 77;
const DEPTH: i16 = 300;
const SUM: u32 = 1 + 2 + 3;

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

/// A name makes any arithmetic sure.
#[inline(never)]
fn named_sum() -> (*const u32, *const RangeInclusive<u32>) {
    (&SUM, &(1..=SUM))
}

#[inline(never)]
fn operator_in_a_variable() -> *const i8 {
    let borrowed = &(-7 % 4);
    borrowed
}

#[inline(never)]
fn negation() -> *const i16 {
    let borrowed = &-DEPTH;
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

#[inline(never)]
fn range() -> *const RangeInclusive<u32> {
    &(5..=6)
}

#[inline(never)]
fn range_in_a_variable() -> *const RangeInclusive<u32> {
    let borrowed = &RangeInclusive::new(PAIR.0, NUMBER + 1);
    borrowed
}

/// One that isn't constant is a temporary, in Rust too.
#[inline(never)]
fn is_up_to(last: u32, number: &u32) -> bool {
    let pointer = ptr::from_ref(number);
    unsafe { (1..=last).contains(&*pointer) }
}

unsafe fn clone(data: *const ()) -> RawWaker {
    println!("clone");
    RawWaker::new(data, &RawWakerVTable::new(clone, wake, wake, forget))
}

unsafe fn wake(_: *const ()) {
    println!("wake");
}

unsafe fn forget(_: *const ()) {}

#[inline(never)]
fn table() -> *const RawWakerVTable {
    &RawWakerVTable::new(clone, wake, wake, forget)
}

#[inline(never)]
fn raw_waker() -> *const RawWaker {
    &RawWaker::new(ptr::null(), &RawWakerVTable::new(clone, wake, wake, forget))
}

#[inline(never)]
fn sizes() -> *const (usize, [usize; 2]) {
    &(size_of::<u64>(), [align_of::<u16>(), 3])
}

struct Limits {
    range: RangeInclusive<RangeInclusive<u8>>,
    size: Option<u64>,
}

#[inline(never)]
fn limits() -> *const Limits {
    let borrowed = &Limits { range: (1..=2)..=(3..=u8::max_value()), size: Some(size_of::<u32>() as u64) };
    borrowed
}

#[inline(never)]
fn nulls() -> *const (*const u8, *mut u8) {
    &(ptr::null(), ptr::null_mut())
}

#[inline(never)]
fn for_good() -> (&'static RangeInclusive<u8>, &'static usize) {
    (&(b'0'..=b'9'), &size_of::<u32>())
}

struct RangeKeeper {
    at: *const RangeInclusive<u32>,
}

trait Keep {
    fn keep(&self) -> RangeKeeper;
    fn address(&self) -> usize;
}

impl Keep for RangeInclusive<u32> {
    fn keep(&self) -> RangeKeeper {
        RangeKeeper { at: self }
    }

    fn address(&self) -> usize {
        ptr::from_ref(self) as usize
    }
}

static SEEN: AtomicUsize = AtomicUsize::new(0);

struct Watched(u32);

impl Watched {
    fn note(&self) {
        if self.0 < 5 {
            SEEN.store(ptr::from_ref(self) as usize, Ordering::Relaxed);
        }
    }
}

impl PartialEq for Watched {
    fn eq(&self, other: &Watched) -> bool {
        self.note();
        self.0 == other.0
    }
}

impl PartialOrd for Watched {
    fn partial_cmp(&self, other: &Watched) -> Option<Order> {
        self.note();
        self.0.partial_cmp(&other.0)
    }
}

impl fmt::Debug for Watched {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        self.note();
        write!(f, "{}", self.0)
    }
}

/// Its `eq` keeps a pointer to the other side, which is of a library's type.
#[derive(Debug)]
struct Mixed(u32);

impl PartialEq<RangeInclusive<u32>> for Mixed {
    fn eq(&self, other: &RangeInclusive<u32>) -> bool {
        SEEN.store(ptr::from_ref(other) as usize, Ordering::Relaxed);
        *other.end() == self.0
    }
}

impl PartialEq<Mixed> for RangeInclusive<u32> {
    fn eq(&self, other: &Mixed) -> bool {
        other == self
    }
}

impl PartialEq<usize> for Mixed {
    fn eq(&self, other: &usize) -> bool {
        SEEN.store(ptr::from_ref(other) as usize, Ordering::Relaxed);
        *other == self.0 as usize
    }
}

/// The program's own method can keep a pointer to what its call borrows, in a type that doesn't show it.
#[inline(never)]
fn by_a_method(beside: *const Pair) -> RangeKeeper {
    assert!(!beside.is_null());
    (5..=6).keep()
}

#[inline(never)]
fn by_a_number(beside: *const Pair) -> usize {
    assert!(!beside.is_null());
    (7..=8).address()
}

/// So can the program's code that a library's method runs.
#[inline(never)]
fn by_a_comparison(beside: *const Pair) -> usize {
    assert!(!beside.is_null() && (Watched(1)..=Watched(9)).contains(&Watched(5)));
    SEEN.load(Ordering::Relaxed)
}

#[inline(never)]
fn by_an_assertion(beside: *const Pair) -> usize {
    assert!(!beside.is_null());
    assert_eq!(Watched(4)..=Watched(9), Watched(4)..=Watched(9));
    SEEN.load(Ordering::Relaxed)
}

/// One impl compares both sides, so it is the program's if either type is.
#[inline(never)]
fn by_mixed_assertions(beside: *const Pair) -> [usize; 3] {
    assert!(!beside.is_null());
    assert_eq!(Mixed(6), 5..=6);
    let right = SEEN.load(Ordering::Relaxed);
    assert_eq!(4..=6, Mixed(6), "the ends of {}", 6);
    let left = SEEN.load(Ordering::Relaxed);
    assert_ne!(Mixed(3), size_of::<u16>());
    [right, left, SEEN.load(Ordering::Relaxed)]
}

/// Only the library's own macros are known to let go of what they borrow. These two bind the same names.
macro_rules! shown {
    ($value:expr) => {
        match (&$value,) {
            (__argument_0,) => __argument_0,
        }
    };
}

#[macro_export(local_inner_macros)]
macro_rules! compared {
    ($left:expr, $right:expr) => {
        match (&$left, &$right) {
            (__left @ _, __right @ _) => if *__left == *__right { __left } else { __right },
        }
    };
}

#[inline(never)]
fn by_a_known_name() -> *const RangeInclusive<u32> {
    shown!(3..=4)
}

#[inline(never)]
fn by_another_known_name() -> *const RangeInclusive<u32> {
    compared!(4..=5, 4..=5)
}

#[inline(never)]
fn by_a_closure(beside: *const Pair) -> usize {
    assert!(!beside.is_null());
    let found = [size_of::<u16>()].binary_search_by(|it| {
        SEEN.store(ptr::from_ref(it) as usize, Ordering::Relaxed);
        it.cmp(&2)
    });
    assert!(found.is_ok());
    SEEN.load(Ordering::Relaxed)
}

#[inline(never)]
fn by_showing(beside: *const Pair) -> usize {
    println!("{:?} {}", Watched(3)..=Watched(9), beside.is_null());
    SEEN.load(Ordering::Relaxed)
}

fn by_the_programs_code() {
    let (keeper, number) = (by_a_method(&PAIR), by_a_number(&PAIR));
    let (compared, searched, shown) = (by_a_comparison(&PAIR), by_a_closure(&PAIR), by_showing(&PAIR));
    let (asserted, named, other) = (by_an_assertion(&PAIR), by_a_known_name(), by_another_known_name());
    let [right, left, size] = by_mixed_assertions(&PAIR);
    overwrite();
    unsafe {
        println!("{:?} {:?}", *keeper.at, *(number as *const RangeInclusive<u32>));
        println!("{} {}", (*(compared as *const Watched)).0, (*(shown as *const Watched)).0);
        println!("{}", *(searched as *const usize));
        println!("{} {:?} {:?}", (*(asserted as *const Watched)).0, *named, *other);
        println!("{:?} {:?}", *(right as *const RangeInclusive<u32>), *(left as *const RangeInclusive<u32>));
        println!("{}", *(size as *const usize));
    }
}

const RANGES: &[RangeInclusive<u8>] = &[1..=2, RangeInclusive::new(3, 4)];
const LENT: &RangeInclusive<usize> = &(1..=size_of::<u16>());
static TABLE: &RawWakerVTable = &RawWakerVTable::new(clone, wake, wake, forget);

macro_rules! of_numbers {
    ($($T:ident)*) => {$({
        #[inline(never)]
        fn least() -> *const $T {
            &$T::min_value()
        }

        #[inline(never)]
        fn most() -> *const $T {
            &$T::max_value()
        }

        let (least, most) = (least(), most());
        overwrite();
        assert!(unsafe { *least == $T::MIN && *most == $T::MAX });
    })*};
}

fn calls() {
    let (range, other, table, raw) = (range(), range_in_a_variable(), table(), raw_waker());
    let (sizes, limits, nulls, for_good) = (sizes(), limits(), nulls(), for_good());
    let (sum, up_to_sum) = named_sum();
    overwrite();
    unsafe {
        println!("{:?} {:?} {:?} {:?}", *range, *other, *sizes, for_good);
        println!("{:?} {:?}", (*limits).range, (*limits).size);
        println!("{} {}", (*nulls).0.is_null(), (*nulls).1.is_null());
        println!("{} {:?}", *sum, *up_to_sum);
        Waker::from_raw(RawWaker::new(ptr::null(), &*table)).wake();
        Waker::from_raw(ptr::read(raw)).clone().wake_by_ref();
        Waker::from_raw(RawWaker::new(ptr::null(), TABLE)).wake_by_ref();
    }
    println!("{RANGES:?} {LENT:?} {} {}", is_up_to(3, &3), is_up_to(3, &4));
    of_numbers!(u8 u16 u32 u64 u128 usize i8 i16 i32 i64 i128 isize);
}

fn main() {
    let (variable, field, element) = (variable(), field(), element());
    let (keeper, not_null) = (in_a_struct(), not_null());
    let (sum, rest, letter, next) = (operator(), operator_in_a_variable(), cast(), of_an_impl());
    let (updated, height) = (update(), negation());
    elsewhere();
    let kept = KEPT.load(Ordering::Relaxed);
    overwrite();
    unsafe {
        println!("{:?} {} {:?}", *variable, *field, *element);
        println!("{:?} {:?} {:?}", *keeper.at, *not_null.as_ptr(), *kept);
        println!("{} {} {} {}", *sum, *rest, *letter, *next);
        println!("{} {} {} {}", (*updated).a, (*updated).b, (*updated).c, *height);
    }
    println!("{}", STEPS[0]());
    calls();
    by_the_programs_code();
}
