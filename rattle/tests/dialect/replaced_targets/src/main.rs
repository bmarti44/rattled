// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Boxes and references that unsafe code replaces while a place that leads through them is in use.

#![allow(unproved_code)]

use std::mem;
use std::ops::{Deref, DerefMut, Index, IndexMut};
use std::ptr::{self, NonNull};

#[derive(Debug, PartialEq)]
struct Point {
    x: u8,
    y: u8,
}

fn point(x: u8) -> Box<Point> {
    Box::new(Point { x, y: 0 })
}

/// Safe to call, though what it holds isn't safe to make.
struct Swap<T>(*mut T, *mut T);

impl<T> Swap<T> {
    fn swap(&self) -> usize {
        unsafe { ptr::swap(self.0, self.1) };
        0
    }
}

impl<T> Drop for Swap<T> {
    fn drop(&mut self) {
        self.swap();
    }
}

fn new_box_after_a_safe_call() {
    let (mut one, mut other) = (point(1), point(2));
    let swap = Swap(&raw mut one, &raw mut other);
    let x = &mut one.x;
    *x += 10;
    swap.swap();
    one.y = 5;
    println!("safe call: {one:?} {other:?}");
    mem::forget(swap);
}

fn new_box_after_a_drop() {
    let (mut one, mut other) = (point(1), point(2));
    let swap = Swap(ptr::from_mut(&mut one), ptr::from_mut(&mut other));
    let x = &mut one.x;
    *x += 10;
    drop(swap);
    one.y = 5;
    println!("drop: {one:?} {other:?}");
}

fn new_box_by_another_type() {
    let (mut one, mut other) = (point(1), point(2));
    let words = ptr::from_mut(&mut one).cast::<usize>();
    let others = ptr::from_mut(&mut other).cast::<usize>();
    let x = &mut one.x;
    *x += 10;
    unsafe { ptr::swap(words, others) };
    one.y = 5;
    println!("another type: {one:?} {other:?}");
}

fn new_target_by_a_safe_call() {
    let (mut first, mut second) = (vec![1], vec![2]);
    let (mut one, mut other) = (&mut first, &mut second);
    let swap = Swap(&raw mut one, &raw mut other);
    one.push(swap.swap());
    mem::forget(swap);
    println!("receiver: {first:?} {second:?}");
}

fn new_target_in_a_slice() {
    let (mut first, mut second) = (vec![1], vec![2]);
    let mut both = [&mut first, &mut second];
    let slice = &mut both[..];
    let pointer = slice.as_mut_ptr();
    slice[0].push({
        unsafe { ptr::swap(pointer, pointer.add(1)) };
        5
    });
    println!("slice: {first:?} {second:?}");
}

fn new_target_in_a_box() {
    let (mut first, mut second) = (vec![1], vec![2]);
    let mut boxed = Box::new(&mut first);
    let pointer = ptr::from_mut(&mut boxed);
    let mut other = Box::new(&mut second);
    boxed.push({
        unsafe { ptr::swap(pointer, &mut other) };
        5
    });
    println!("box: {first:?} {second:?}");
}

#[derive(Debug)]
struct Sum(u8);

impl std::ops::AddAssign<u8> for Sum {
    fn add_assign(&mut self, other: u8) {
        self.0 += other;
    }
}

fn new_target_of_a_sum() {
    let (mut first, mut second) = (Sum(1), Sum(2));
    let (mut one, mut other) = (&mut first, &mut second);
    let swap = Swap(ptr::from_mut(&mut one), ptr::from_mut(&mut other));
    *one += swap.swap() as u8 + 5;
    mem::forget(swap);
    println!("sum: {first:?} {second:?}");
}

/// Its `*` gives the box that lies in it.
struct Wrap(Box<Point>);

impl Deref for Wrap {
    type Target = Box<Point>;

    fn deref(&self) -> &Box<Point> {
        &self.0
    }
}

impl DerefMut for Wrap {
    fn deref_mut(&mut self) -> &mut Box<Point> {
        &mut self.0
    }
}

/// So does its `[]`.
struct Both {
    left: Box<Point>,
    right: Box<Point>,
}

impl Index<usize> for Both {
    type Output = Box<Point>;

    fn index(&self, index: usize) -> &Box<Point> {
        if index == 0 { &self.left } else { &self.right }
    }
}

impl IndexMut<usize> for Both {
    fn index_mut(&mut self, index: usize) -> &mut Box<Point> {
        if index == 0 { &mut self.left } else { &mut self.right }
    }
}

struct Row<'a>(&'a mut Vec<usize>);

impl<'a> Deref for Row<'a> {
    type Target = &'a mut Vec<usize>;

    fn deref(&self) -> &&'a mut Vec<usize> {
        &self.0
    }
}

impl<'a> DerefMut for Row<'a> {
    fn deref_mut(&mut self) -> &mut &'a mut Vec<usize> {
        &mut self.0
    }
}

fn new_box_through_an_own_deref() {
    let mut wrap = Wrap(point(1));
    let pointer: *mut Box<Point> = &raw mut *wrap;
    let x = &mut wrap.0.x;
    *x += 10;
    unsafe { *pointer = point(9) };
    let more = point(7);
    wrap.0.y = 5;
    println!("own deref: {:?} {more:?}", wrap.0);
}

fn new_box_through_an_own_index() {
    let mut both = Both { left: point(1), right: point(3) };
    let pointer: *mut Box<Point> = &raw mut both[0];
    let x = &mut both.left.x;
    *x += 10;
    unsafe { *pointer = point(9) };
    let more = point(7);
    both.left.y = 5;
    println!("own index: {:?} {:?} {more:?}", both.left, both.right);
}

fn swapped_through_both() {
    let (mut both, mut wrap) = (Both { left: point(1), right: point(3) }, Wrap(point(2)));
    let (left, inner): (*mut Box<Point>, *mut Box<Point>) = (&raw mut both[0], &raw mut *wrap);
    let (x, other) = (&mut both.left.x, &mut wrap.0.x);
    *x += 10;
    *other += 20;
    unsafe { ptr::swap(left, inner) };
    both.left.y = 5;
    wrap.0.y = 6;
    println!("both: {:?} {:?}", both.left, wrap.0);
}

fn new_target_through_an_own_deref() {
    let (mut first, mut second) = (vec![1], vec![2]);
    let (mut row, mut other) = (Row(&mut first), &mut second);
    let pointer: *mut &mut Vec<usize> = &raw mut *row;
    row.0.push({
        unsafe { ptr::swap(pointer, &raw mut other) };
        5
    });
    println!("own receiver: {first:?} {second:?}");
}

fn new_target_in_a_slice_of_an_array() {
    let (mut first, mut second) = (vec![1], vec![2]);
    let mut both = [&mut first, &mut second];
    let pointer = (&mut both[..]).as_mut_ptr();
    both[0].push({
        unsafe { ptr::swap(pointer, pointer.add(1)) };
        5
    });
    println!("slice of an array: {first:?} {second:?}");
}

/// Its `[]` gives a box that only a raw pointer leads to.
struct Elsewhere(*mut Box<[usize]>);

impl Index<usize> for Elsewhere {
    type Output = Box<[usize]>;

    fn index(&self, _: usize) -> &Box<[usize]> {
        unsafe { &*self.0 }
    }
}

/// The index comes first in a `let`, as the error for `elsewhere[0][{ .. }]` says.
fn index_of_a_new_box() {
    let mut row: Box<[usize]> = Box::new([1, 2]);
    let elsewhere = Elsewhere(&raw mut row);
    let index = {
        unsafe { *elsewhere.0 = Box::new([3, 4]) };
        1
    };
    println!("index: {}", elsewhere[0][index]);
}

/// The operands use what the target leads through, and replace nothing.
fn targets_that_stay() {
    let mut numbers = vec![1, 2];
    numbers.push(numbers.len());
    let mut boxed = point(3);
    boxed.x += boxed.x;
    let mut rows = Box::new([1, 2, 3]);
    rows[0] += rows[2];
    let last = rows[rows.len() - 1];
    let mut sum = Sum(1);
    let lent = &mut sum;
    *lent += last;
    *lent += numbers.len() as u8;
    println!("stay: {numbers:?} {boxed:?} {rows:?} {sum:?}");
}

fn beside_the_receiver(all: &mut Vec<usize>, other: *const &mut Vec<usize>) {
    all.push(all.len() + unsafe { other.read() }.len());
}

/// The box is borrowed once, since the unsafe code might replace it as far as the compiler knows.
fn between_two_borrows(pair: &mut Box<(u8, u8)>, other: *const Box<(u8, u8)>) -> bool {
    let inside = &mut **pair;
    let first = &mut inside.0;
    let is_there = unsafe { other.as_ref() }.is_some();
    let second = &mut inside.1;
    (*first, *second) = (3, 4);
    is_there
}

fn through_its_pointer(all: &mut Vec<usize>, other: *const &mut Vec<usize>) {
    all.push(all.len() + unsafe { ptr::read(&raw const other).as_ref() }.unwrap().len());
}

fn by_an_offset(all: &mut Vec<usize>, other: NonNull<&mut Vec<usize>>) {
    all.push(all.len() + usize::from(unsafe { other.add(1).sub(1) } == other));
}

/// No pointer leads to these parameters themselves, so nothing can replace them.
fn parameters_that_stay() {
    let (mut all, mut others) = (vec![1], vec![1, 2, 3]);
    let mut other = &mut others;
    let pointer = &raw mut other;
    beside_the_receiver(&mut all, pointer);
    through_its_pointer(&mut all, pointer);
    by_an_offset(&mut all, NonNull::new(pointer).unwrap());
    let (mut pair, elsewhere) = (Box::new((1, 2)), Box::new((5, 6)));
    let is_there = between_two_borrows(&mut pair, &elsewhere);
    println!("parameters: {all:?} {pair:?} {is_there}");
}

fn main() {
    new_box_after_a_safe_call();
    new_box_after_a_drop();
    new_box_by_another_type();
    new_target_by_a_safe_call();
    new_target_in_a_slice();
    new_target_in_a_box();
    new_target_of_a_sum();
    new_box_through_an_own_deref();
    new_box_through_an_own_index();
    swapped_through_both();
    new_target_through_an_own_deref();
    new_target_in_a_slice_of_an_array();
    index_of_a_new_box();
    targets_that_stay();
    parameters_that_stay();
}
