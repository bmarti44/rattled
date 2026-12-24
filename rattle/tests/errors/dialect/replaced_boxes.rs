// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

use std::ops::{Deref, DerefMut, Index, Range};
use std::ptr;

struct Rows {
    row: Box<[u8; 2]>,
    rows: Box<[Box<[u8; 2]>; 2]>,
}

fn itself(rows: *mut Rows) -> *mut Rows {
    rows
}

fn indices(pointer: *mut Rows) -> u8 {
    unsafe {
        let by_call = (*itself(pointer)).row[{
            (*pointer).row = Box::new([7, 8]);
            1
        }];
        let by_cast = (*(pointer as *mut Rows)).row[{
            (*pointer).row = Box::new([9, 10]);
            1
        }];
        let by_index = (*pointer).rows[1][{
            (*pointer).rows[1] = Box::new([11, 12]);
            0
        }];
        by_call + by_cast + by_index
    }
}

fn index_of_a_variable(mut rows: Rows) -> u8 {
    let pointer = &raw mut rows;
    rows.row[{
        unsafe { (*pointer).row = Box::new([14, 15]) };
        1
    }]
}

fn address(it: &(String, String)) -> *const String {
    &it.1
}

fn part_of_a_box() {
    let boxed = Box::new((String::from("first"), String::from("second")));
    let pointer = address(&boxed);
    let first = boxed.0;
    println!("{first} {}", unsafe { &*pointer });
}

fn part_of_an_array() {
    let array = [String::from("first"), String::from("second")];
    let pointer = ptr::from_ref(&array[1]);
    let [first, _] = array;
    println!("{first} {}", unsafe { &*pointer });
}

struct Pair([String; 2]);

impl Deref for Pair {
    type Target = [String; 2];

    fn deref(&self) -> &[String; 2] {
        &self.0
    }
}

impl DerefMut for Pair {
    fn deref_mut(&mut self) -> &mut [String; 2] {
        &mut self.0
    }
}

fn part_of_an_array_in_a_value() {
    let mut pair = Pair([String::from("first"), String::from("second")]);
    let pointer = &raw mut (*pair)[1];
    let [first, _] = pair.0;
    unsafe { *pointer = first };
}

struct Elsewhere(*mut Box<[u8]>);

impl Index<usize> for Elsewhere {
    type Output = Box<[u8]>;

    fn index(&self, _: usize) -> &Box<[u8]> {
        unsafe { &*self.0 }
    }
}

fn index_of_a_value_elsewhere(elsewhere: Elsewhere) -> u8 {
    let pointer = elsewhere.0;
    elsewhere[0][{
        unsafe { *pointer = Box::new([3, 4]) };
        1
    }]
}

struct Loud(&'static str);

impl Drop for Loud {
    fn drop(&mut self) {
        print!(" -{}", self.0);
    }
}

fn put_last<T>(at: &Range<*mut T>, it: T) {
    unsafe { *at.end.sub(1) = it }
}

/// Only an argument of the range's type is a raw pointer.
fn part_of_an_array_by_its_range() {
    let mut array = [Loud("a"), Loud("b")];
    let range: Range<*mut Loud> = array.as_mut_ptr_range();
    let [_first, _] = array;
    put_last(&range, Loud("c"));
}

// These are fine.

fn each_of_an_array_by_a_rest() {
    let array = [String::from("first"), String::from("second"), String::from("third")];
    let pointer = ptr::from_ref(&array[1]);
    let length = unsafe { &*pointer }.len();
    let [first, rest @ ..] = array;
    println!("{first} {rest:?} {length}");
}

fn each_of_an_array() {
    let array = [String::from("first"), String::from("second")];
    let pointer = ptr::from_ref(&array[1]);
    let length = unsafe { &*pointer }.len();
    let [first, second] = array;
    println!("{first} {second} {length}");
}

fn all_of_a_box() {
    let boxed = Box::new((String::from("first"), String::from("second")));
    let all = *boxed;
    let (first, second) = all;
    println!("{first} {}", unsafe { &*ptr::from_ref(&second) });
}

fn all_of_an_array() {
    let array = [String::from("first"), String::from("second")];
    let length = array[1].len();
    let [first, second] = { array };
    println!("{first} {length} {}", unsafe { &*ptr::from_ref(&second) });
}

fn an_array_that_nothing_borrows(array: [String; 2]) {
    let [first, second] = array;
    println!("{first} {}", unsafe { &*ptr::from_ref(&second) });
}

fn with_no_unsafe_code(boxed: Box<(String, String)>, array: [String; 2]) -> usize {
    let lent = &array[1];
    let length = lent.len();
    let first = boxed.0;
    let [other, _] = array;
    first.len() + other.len() + length
}

fn an_index_first(mut rows: Rows) -> u8 {
    let pointer = &raw mut rows;
    let index = {
        unsafe { (*pointer).row = Box::new([14, 15]) };
        1
    };
    rows.row[index]
}

fn index_by_a_condition(rows: &mut [Box<[u8; 2]>], is_right: bool) -> u8 {
    let _range = rows.as_mut_ptr_range();
    rows[0][if is_right { 1 } else { 0 }]
}

fn each_of_an_array_by_a_test(mut array: [Option<String>; 2]) -> Option<String> {
    let _range = array.as_mut_ptr_range();
    let [first @ Some(_), second] = array else {
        return None;
    };
    drop(second);
    first
}

fn main() {}
