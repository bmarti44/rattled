// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Boxes and references that a raw pointer replaces, where another reference leads to the place in use, or where only
//! a longer type of the caller shows the pointer.

#![allow(unproved_code)]

use std::cell::Cell;
use std::collections::VecDeque;
use std::mem::{self, ManuallyDrop};
use std::ops::Range;
use std::ptr::{self, NonNull};

#[derive(Debug)]
struct Point { x: u8, y: u8 }
fn point(x: u8) -> Box<Point> { Box::new(Point { x, y: 0 }) }

#[derive(Debug)]
struct Sum(u8);
impl std::ops::AddAssign<u8> for Sum { fn add_assign(&mut self, other: u8) { self.0 += other; } }

struct Holder<'a, 'b>(&'a mut &'b mut Vec<usize>);

#[derive(Clone, Copy)]
struct Shared<'a>(&'a Cell<Box<Point>>);

macro_rules! two { ($a:ident, $b:ident) => { let (mut $a, mut $b) = (vec![1usize], vec![2usize]); } }

// The place is reached through a reference to what the pointer leads to.

fn by_reference() {
    two!(first, second);
    let (mut one, mut other) = (&mut first, &mut second);
    let (p, q) = (&raw mut one, &raw mut other);
    let slot = &mut one;
    slot.push({ unsafe { ptr::swap(p, q) }; 5 });
    println!("by reference: {first:?} {second:?}");
}

fn by_box() {
    let (mut one, mut other) = (Box::new(vec![1]), Box::new(vec![2]));
    let (p, q) = (&raw mut one, &raw mut other);
    let slot = &mut one;
    slot.push({ unsafe { ptr::swap(p, q) }; 5 });
    println!("by box: {one:?} {other:?}");
}

fn by_box_freed() {
    let mut one = Box::new(vec![1]);
    let p = &raw mut one;
    let slot = &mut one;
    let old = unsafe { ptr::read(p) };
    slot.push({ unsafe { ptr::write(p, Box::new(vec![9])) }; 5 });
    println!("by box, kept: {old:?} {one:?}");
}

fn by_sum() {
    let (mut first, mut second) = (Sum(1), Sum(2));
    let (mut one, mut other) = (&mut first, &mut second);
    let (p, q) = (&raw mut one, &raw mut other);
    let slot = &mut one;
    **slot += { unsafe { ptr::swap(p, q) }; 5 };
    println!("by sum: {first:?} {second:?}");
}

fn by_loop() {
    two!(first, second);
    let mut third = vec![3];
    let mut spare = &mut third;
    let q = &raw mut spare;
    let mut both = [&mut first, &mut second];
    let p = both.as_mut_ptr();
    for (i, slot) in both.iter_mut().enumerate() {
        slot.push({ unsafe { ptr::swap(p.add(i), q) }; 5 });
    }
    println!("by loop: {first:?} {second:?} {third:?}");
}

fn by_closure() {
    two!(first, second);
    let (mut one, mut other) = (&mut first, &mut second);
    let (p, q) = (&raw mut one, &raw mut other);
    let slot = &mut one;
    (|| slot.push({ unsafe { ptr::swap(p, q) }; 5 }))();
    println!("by closure: {first:?} {second:?}");
}

fn by_payload() {
    two!(first, second);
    let (mut one, mut other) = (Some(&mut first), &mut second);
    let p = (&raw mut one).cast::<&mut Vec<usize>>();
    let q = &raw mut other;
    if let Some(slot) = &mut one { slot.push({ unsafe { ptr::swap(p, q) }; 5 }); }
    println!("by payload: {first:?} {second:?}");
}

fn by_subslice() {
    two!(first, second);
    let mut both = [&mut first, &mut second];
    let p = both.as_mut_ptr();
    let tail = &mut both[..];
    tail[0].push({ unsafe { ptr::swap(p, p.add(1)) }; 5 });
    println!("by subslice: {first:?} {second:?}");
}

fn itself<T>(it: &mut T) -> &mut T { it }

fn by_function() {
    two!(first, second);
    let (mut one, mut other) = (&mut first, &mut second);
    let (p, q) = (&raw mut one, &raw mut other);
    let slot = itself(&mut one);
    slot.push({ unsafe { ptr::swap(p, q) }; 5 });
    println!("by function: {first:?} {second:?}");
}

// The pointer is only an argument of a type here.

fn put<T>(at: &Range<*mut T>, it: T) { unsafe { *at.start = it } }
fn swap_ends<T>(at: &Range<*mut T>) -> usize { unsafe { ptr::swap(at.start, at.end.sub(1)) }; 5 }
fn ends<T>(a: &mut T, b: &mut T) -> (*mut T, *mut T) { (a, b) }
fn swap_pair<T>(at: &(*mut T, *mut T)) -> usize { unsafe { ptr::swap(at.0, at.1) }; 5 }
fn maybe<T>(a: &mut T) -> Option<NonNull<T>> { Some(NonNull::from(a)) }
fn put_maybe<T>(at: &Option<NonNull<T>>, it: T) { unsafe { *at.unwrap().as_ptr() = it } }

/// Only the standard library makes the pointers here.
fn box_by_range() {
    let mut one = [point(1)];
    let range: Range<*mut Box<Point>> = one.as_mut_ptr_range();
    let x = &mut one[0].x;
    *x += 10;
    put(&range, point(9));
    let more = point(7);
    one[0].y = 5;
    println!("box by range: {one:?} {more:?}");
}

fn box_by_range_of_one() {
    let mut one = point(1);
    let range: Range<*mut Box<Point>> = std::slice::from_mut(&mut one).as_mut_ptr_range();
    let x = &mut one.x;
    *x += 10;
    put(&range, point(9));
    let more = point(7);
    one.y = 5;
    println!("box by range of one: {one:?} {more:?}");
}

fn receiver_by_range() {
    let (mut first, mut second) = (vec![1], vec![2]);
    let mut both = [&mut first, &mut second];
    let range: Range<*mut &mut Vec<usize>> = both.as_mut_ptr_range();
    both[0].push(swap_ends(&range));
    println!("receiver by range: {first:?} {second:?}");
}

fn box_by_tuple() {
    let (mut one, mut other) = (point(1), point(2));
    let both: (*mut Box<Point>, *mut Box<Point>) = ends(&mut one, &mut other);
    let x = &mut one.x;
    *x += 10;
    swap_pair(&both);
    one.y = 5;
    println!("box by tuple: {one:?} {other:?}");
}

fn box_by_option() {
    let mut one = point(1);
    let at: Option<NonNull<Box<Point>>> = maybe(&mut one);
    let x = &mut one.x;
    *x += 10;
    put_maybe(&at, point(9));
    let more = point(7);
    one.y = 5;
    println!("box by option: {one:?} {more:?}");
}

// The pointer is made from a part, a payload, a binding or a whole.

struct Parts { a: Box<Point>, b: Box<Point> }

fn deque() {
    two!(first, second);
    let mut both = VecDeque::from([&mut first, &mut second]);
    let pointer = &raw mut both[0];
    let mut third = vec![3]; let mut other = &mut third;
    both[0].push({ unsafe { ptr::swap(pointer, &raw mut other) }; 5 });
    println!("deque: {first:?} {second:?} {third:?}");
}

fn split() {
    two!(first, second);
    let mut both = [&mut first, &mut second];
    let (left, right) = both.split_at_mut(1);
    let (pointer, other) = (&raw mut left[0], &raw mut right[0]);
    left[0].push({ unsafe { ptr::swap(pointer, other) }; 5 });
    println!("split: {first:?} {second:?}");
}

fn subslice() {
    two!(first, second);
    let mut both = [&mut first, &mut second];
    let tail = &mut both[0..];
    let pointer = tail.as_mut_ptr();
    let tail = &mut tail[..2];
    tail[0].push({ unsafe { ptr::swap(pointer, pointer.add(1)) }; 5 });
    println!("subslice: {first:?} {second:?}");
}

fn by_ref_binding() {
    let mut pair = (point(1), point(2));
    let (ref mut one, ref mut other) = pair;
    let (p, q) = (&raw mut *one, &raw mut *other);
    let x = &mut one.x;
    *x += 10;
    unsafe { ptr::swap(p, q) };
    one.y = 5;
    println!("by ref binding: {pair:?}");
}

fn by_default_binding() {
    let mut all = [point(1), point(2)];
    let mut spare = point(3);
    for one in all.iter_mut() {
        let p = ptr::from_mut(one);
        let x = &mut one.x;
        *x += 10;
        unsafe { ptr::swap(p, &mut spare) };
        one.y = 5;
    }
    println!("by default binding: {all:?} {spare:?}");
}

fn option_payload() {
    let mut it = Some(point(1));
    let mut spare = point(3);
    let q = &raw mut spare;
    if let Some(one) = &mut it {
        let p = &raw mut *one;
        let x = &mut one.x;
        *x += 10;
        unsafe { ptr::swap(p, q) };
        one.y = 5;
    }
    println!("option payload: {it:?} {spare:?}");
}

fn manually() {
    let mut one = ManuallyDrop::new(point(1));
    let mut other = point(2);
    let p: *mut Box<Point> = &raw mut *one;
    let x = &mut one.x;
    *x += 10;
    unsafe { ptr::swap(p, &raw mut other) };
    one.y = 5;
    println!("manually: {:?} {other:?}", *one);
}

fn nested_boxes() {
    let (mut one, mut other) = (Box::new(point(1)), point(2));
    let p: *mut Box<Point> = &raw mut *one;
    let x = &mut one.x;
    *x += 10;
    unsafe { ptr::swap(p, &raw mut other) };
    one.y = 5;
    println!("nested boxes: {one:?} {other:?}");
}

fn whole_of_a_part() {
    let mut it = (Parts { a: point(1), b: point(2) }, 0u8);
    let p = (&raw mut it).cast::<Parts>();
    let x = &mut it.0.a.x;
    *x += 10;
    unsafe { ptr::swap(&raw mut (*p).a, &raw mut (*p).b) };
    it.0.a.y = 5;
    println!("whole of a part: {:?} {:?}", it.0.a, it.0.b);
}

fn in_a_closure() {
    let (mut one, mut other) = (point(1), point(2));
    let mut act = || {
        let (p, q) = (&raw mut one, &raw mut other);
        let x = &mut one.x;
        *x += 10;
        unsafe { ptr::swap(p, q) };
        one.y = 5;
    };
    act();
    println!("in a closure: {one:?} {other:?}");
}

fn owned_by_a_closure() {
    let (mut one, mut other) = (point(1), point(2));
    let act = move || {
        let mut one = one;
        let (p, q) = (&raw mut one, &raw mut other);
        let x = &mut one.x;
        *x += 10;
        unsafe { ptr::swap(p, q) };
        one.y = 5;
        println!("owned by a closure: {one:?} {other:?}");
    };
    act();
}

fn opened_between() {
    let (mut one, mut two, mut other) = (point(1), Box::new((point(3), 1u8)), point(2));
    let (p, q) = (&raw mut one, &raw mut other);
    let r = &raw mut two.0;
    let x = &mut one.x;
    let y = &mut two.0.x;
    *x += 10;
    *y += 10;
    unsafe { ptr::swap(p, r) };
    two.0.y = 6;
    one.y = 5;
    unsafe { ptr::swap(p, q) };
    let w = &mut two.1;
    *w = 9;
    one.y += 1;
    println!("opened between: {one:?} {two:?} {other:?}");
}

fn in_branches(flag: bool) {
    let (mut one, mut two, mut other) = (point(1), point(3), point(2));
    let (p, q) = (&raw mut one, &raw mut other);
    let x = &mut one.x;
    *x += 10;
    if flag { unsafe { ptr::swap(p, q) } } else { two.x = 1; }
    match flag { true => two.x += 1, false => {} }
    one.y = 5;
    println!("in branches: {one:?} {two:?} {other:?}");
}

fn by_a_write() {
    let (mut one, mut two) = (point(1), point(3));
    let p = &raw mut one;
    let x = &mut one.x;
    *x += 10;
    unsafe { p.write(point(9)) };
    let y = &mut two.x;
    one.y = 5;
    let q = p.cast::<Box<Point>>();
    unsafe { *q = point(8) };
    one.x += 5;
    println!("by a write: {one:?} {two:?}");
}

/// The pointers are used as bytes, but they are made from the references.
fn by_bytes() {
    two!(first, second);
    let (mut one, mut other) = (&mut first, &mut second);
    let (p, q) = (&raw mut one as *mut u8, &raw mut other as *mut u8);
    let slot = &mut one;
    slot.push({ unsafe { ptr::swap_nonoverlapping(p, q, size_of::<usize>()) }; 5 });
    println!("by bytes: {first:?} {second:?}");
}

fn box_by_bytes() {
    let (mut one, mut other) = (point(1), point(2));
    let (p, q) = (&raw mut one as *mut u8, &raw mut other as *mut u8);
    let x = &mut one.x;
    *x += 10;
    unsafe { ptr::swap_nonoverlapping(p, q, size_of::<usize>()) };
    one.y = 5;
    println!("box by bytes: {one:?} {other:?}");
}

// Reading what these lead to gives a pointer that can write.

fn keep<T>(it: &mut T) -> *const *mut T { Box::leak(Box::new(ptr::from_mut(it))) }
fn swap_kept<T>(at: *const *mut T, other: &mut T) -> usize { unsafe { ptr::swap(at.read(), other) }; 5 }
fn keep_non_null<T>(it: &mut T) -> *const NonNull<T> { Box::leak(Box::new(NonNull::from(it))) }
fn swap_non_null<T>(at: *const NonNull<T>, other: &mut T) -> usize { unsafe { ptr::swap(at.read().as_ptr(), other) }; 5 }

fn by_a_pointer_to_a_pointer() {
    two!(first, second);
    let (mut one, mut other) = (&mut first, &mut second);
    let at: *const *mut &mut Vec<usize> = keep(&mut one);
    let slot = &mut one;
    slot.push(swap_kept(at, &mut other));
    println!("by a pointer to a pointer: {first:?} {second:?}");
}

fn by_a_pointer_to_non_null() {
    two!(first, second);
    let (mut one, mut other) = (&mut first, &mut second);
    let at: *const NonNull<&mut Vec<usize>> = keep_non_null(&mut one);
    let slot = &mut one;
    slot.push(swap_non_null(at, &mut other));
    println!("by a pointer to a `NonNull`: {first:?} {second:?}");
}

fn by_a_copied_reference() {
    two!(first, second);
    let (mut one, mut other) = (&mut first, &mut second);
    let slot = &mut one;
    let twin: &mut &mut Vec<usize> = unsafe { ptr::read(&slot) };
    slot.push({ mem::swap(twin, &mut other); 5 });
    println!("by a copied reference: {first:?} {second:?}");
}

/// Only the types before the casts show what the pointers lead to.
fn box_by_words() {
    let (mut one, mut other) = (point(1), point(2));
    let (p, q) = (&raw const one as *mut usize, &raw const other as *mut usize);
    let x = &mut one.x;
    *x += 10;
    unsafe { ptr::swap(p, q) };
    one.y = 5;
    println!("box by words: {one:?} {other:?}");
}

fn by_a_pointer_to_a_cell() {
    two!(first, second);
    let (mut one, other) = (&mut first, Cell::new(&mut second));
    let cell: *const Cell<&mut Vec<usize>> = Cell::from_mut(&mut one);
    let slot = &mut one;
    slot.push({ unsafe { (*cell).swap(&*ptr::from_ref(&other)) }; 5 });
    println!("by a pointer to a cell: {first:?} {second:?}");
}

fn box_by_a_pointer_to_a_cell() {
    let (mut one, other) = (point(1), Cell::new(point(2)));
    let cell: *const Cell<Box<Point>> = Cell::from_mut(&mut one);
    let x = &mut one.x;
    *x += 10;
    unsafe { (*cell).swap(&other) };
    one.y = 5;
    println!("box by a pointer to a cell: {one:?} {:?}", other.into_inner());
}

// No type shows a raw pointer here.

fn transmuted() {
    two!(first, second);
    let (mut one, mut other) = (&mut first, &mut second);
    let twin = unsafe { mem::transmute::<&mut &mut Vec<usize>, &mut &mut Vec<usize>>(&mut one) };
    let slot = &mut one;
    slot.push({ mem::swap(twin, &mut other); 5 });
    println!("transmuted: {first:?} {second:?}");
}

fn box_transmuted() {
    let (mut one, mut other) = (point(1), point(2));
    let twin = unsafe { mem::transmute::<&mut Box<Point>, &mut Box<Point>>(&mut one) };
    let x = &mut one.x;
    *x += 10;
    mem::swap(twin, &mut other);
    one.y = 5;
    println!("box transmuted: {one:?} {other:?}");
}

/// The type that is written shows no `&mut`.
fn holder_transmuted() {
    two!(first, second);
    let (mut one, mut other) = (&mut first, &mut second);
    let words = unsafe { mem::transmute::<Holder, [usize; 1]>(Holder(&mut one)) };
    let holder = unsafe { mem::transmute::<[usize; 1], Holder>(words) };
    let twin = unsafe { mem::transmute::<[usize; 1], Holder>(words) };
    holder.0.push({ mem::swap(twin.0, &mut other); 5 });
    println!("holder transmuted: {first:?} {second:?}");
}

/// All that is transmuted is `Copy`.
fn shared_transmuted() {
    let mut one = point(1);
    let shared = unsafe { mem::transmute::<Shared, Shared>(Shared(Cell::from_mut(&mut one))) };
    let x = &mut one.x;
    *x += 10;
    shared.0.set(point(9));
    let more = point(7);
    one.y = 5;
    println!("shared transmuted: {one:?} {more:?}");
}

// A closure is made before the target is replaced, and runs after that.

fn captured_reference() {
    let (mut first, mut second) = (Point { x: 1, y: 0 }, Point { x: 2, y: 0 });
    let (mut one, mut other) = (&mut first, &mut second);
    let (p, q) = (&raw mut one, &raw mut other);
    let mut act = || { let mut inner = || one.y += 100; inner(); one.x };
    unsafe { ptr::swap(p, q) };
    let x = act();
    println!("captured reference: {first:?} {second:?} {x}");
}

fn captured_slice() {
    let (mut one, mut other): (&mut [u8], &mut [u8]) = (&mut [1], &mut [2]);
    let (p, q) = (&raw mut one, &raw mut other);
    let mut act = || one[0] += 10;
    unsafe { ptr::swap(p, q) };
    act();
    println!("captured slice: {one:?} {other:?}");
}

fn captured_content() {
    let (mut one, mut other) = (point(1), point(2));
    let (p, q) = (&raw mut one, &raw mut other);
    let all = &mut *one;
    let mut act = || all.y += 100;
    unsafe { ptr::swap(p, q) };
    act();
    println!("captured content: {one:?} {other:?}");
}

fn captured_box() {
    let (mut one, mut other) = (point(1), point(2));
    let (p, q) = (&raw mut one, &raw mut other);
    let show = || format!("{one:?} {}", one.x);
    unsafe { ptr::swap(p, q) };
    println!("captured box: {}", show());
}

fn owned_box() {
    let (mut one, mut other) = (point(1), point(2));
    let (p, q) = (&raw mut one, &raw mut other);
    unsafe { ptr::swap(p, q) };
    let mut act = move || { one.y += 100; one.x };
    println!("owned box: {} {other:?}", act());
}

fn by_read_and_write() {
    let mut one = point(1);
    let slot = &mut one;
    let x = &mut slot.x;
    *x += 10;
    let old = unsafe { ptr::read(slot) };
    unsafe { ptr::write(slot, point(old.x + 1)) };
    slot.y = 5;
    println!("by read and write: {one:?} {old:?}");
}

fn main() {
    by_reference();
    by_box();
    by_box_freed();
    by_sum();
    by_loop();
    by_closure();
    by_payload();
    by_subslice();
    by_function();
    box_by_range();
    box_by_range_of_one();
    receiver_by_range();
    box_by_tuple();
    box_by_option();
    deque();
    split();
    subslice();
    by_ref_binding();
    by_default_binding();
    option_payload();
    manually();
    nested_boxes();
    whole_of_a_part();
    in_a_closure();
    owned_by_a_closure();
    opened_between();
    in_branches(true);
    in_branches(false);
    by_a_write();
    by_bytes();
    box_by_bytes();
    by_a_pointer_to_a_pointer();
    by_a_pointer_to_non_null();
    by_a_copied_reference();
    box_by_words();
    by_a_pointer_to_a_cell();
    box_by_a_pointer_to_a_cell();
    transmuted();
    box_transmuted();
    holder_transmuted();
    shared_transmuted();
    captured_reference();
    captured_slice();
    captured_content();
    captured_box();
    owned_box();
    by_read_and_write();
}
