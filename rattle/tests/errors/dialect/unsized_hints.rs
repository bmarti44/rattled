// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Rust coerces these calls' arguments, so the `?Sized` `T` is `str`, `[u8]`, `dyn Shape` or `Path` there. None of these
// is a type here, so `T` would be the argument's type, and the result would be coerced.

use std::cell::RefCell;
use std::ffi::{CStr, CString, OsStr, OsString};
use std::path::{Path, PathBuf};
use std::pin::Pin;
use std::rc::Rc;
use std::sync::{Arc, Mutex};

fn pick<T: ?Sized>(x: &T) -> &T {
    x
}

fn pick_mut<T: ?Sized>(x: &mut T) -> &mut T {
    x
}

struct Holder;

impl Holder {
    fn give<'a, T: ?Sized>(&self, x: &'a T) -> &'a T {
        x
    }
}

fn length(text: &str) -> usize {
    text.len()
}

fn text(text: String) {
    let _: &str = pick(&text);
    length(pick(&text));
    let _: &str = Holder.give(&text);
}

fn slices(mut list: Vec<u8>) {
    let _: &[u8] = pick(&list);
    let _: &[u8] = pick(&[1, 2]);
    let _: &mut [u8] = pick_mut(&mut list);
}

trait Shape {}

impl Shape for u8 {}

fn objects(mut x: u8) {
    let _: &dyn Shape = pick(&x);
    let _: &mut dyn Shape = pick_mut(&mut x);
}

fn names(path: PathBuf, os: OsString, c: CString) {
    let _: &Path = pick(&path);
    let _: &OsStr = pick(&os);
    let _: &CStr = pick(&c);
}

fn pass_box<T: ?Sized>(x: Box<T>) -> Box<T> {
    x
}

fn pass_pin<T: ?Sized>(x: Pin<Box<T>>) -> Pin<Box<T>> {
    x
}

fn pass_rc<T: ?Sized>(x: Rc<T>) -> Rc<T> {
    x
}

fn pass_arc<T: ?Sized>(x: Arc<T>) -> Arc<T> {
    x
}

fn owners() {
    let _: Box<[u8]> = pass_box(Box::new([1]));
    let _: Box<dyn Shape> = pass_box(Box::new(1u8));
    let _: Pin<Box<dyn Shape>> = pass_pin(Box::pin(1u8));
    let _: Rc<dyn Shape> = pass_rc(Rc::new(1u8));
    let _: Arc<dyn Shape> = pass_arc(Arc::new(1u8));
}

// A `RefCell` or a `Mutex` may end in such a type.

fn pass_shared<T: ?Sized>(x: Rc<RefCell<T>>) -> Rc<RefCell<T>> {
    x
}

fn pass_lent<T: ?Sized>(x: &RefCell<T>) -> &RefCell<T> {
    x
}

fn pass_locked<T: ?Sized>(x: Arc<Mutex<T>>) -> Arc<Mutex<T>> {
    x
}

fn tails(cell: RefCell<u8>) {
    let _: &RefCell<dyn Shape> = pass_lent(&cell);
    let _: Rc<RefCell<dyn Shape>> = pass_shared(Rc::new(cell));
    let _: Arc<Mutex<dyn Shape>> = pass_locked(Arc::new(Mutex::new(1u8)));
}

trait Own {
    fn own(x: &Self) -> &Self {
        x
    }
}

impl<T: ?Sized> Own for T {}

fn of_a_trait(text: String) {
    let _: &str = Own::own(&text);
}

// These are fine.

fn written(text: String, mut list: Vec<u8>) {
    let _: &str = pick::<String>(&text);
    let _: &[u8] = Holder.give::<Vec<u8>>(&list);
    let _: &mut [u8] = pick_mut::<Vec<u8>>(&mut list);
}

fn written_for_an_owner() {
    let _: Box<dyn Shape> = pass_box::<u8>(Box::new(1));
    let _: Rc<dyn Shape> = pass_rc::<u8>(Rc::new(1));
}

impl<T: ?Sized> Shape for RefCell<T> {}

// The whole `RefCell` becomes the `dyn` here, and not what it ends in.
fn for_another_dyn(cell: RefCell<u8>) {
    let _: &dyn Shape = pass_lent(&cell);
    let _: Rc<dyn Shape> = pass_shared(Rc::new(cell));
}

fn with_a_size() {
    let _: Box<dyn Shape> = Box::new(1u8);
    let _: Box<[u8]> = Box::new([1]);
    let _: Pin<Box<dyn Shape>> = Box::pin(1u8);
    let _: Rc<dyn Shape> = Rc::new(1u8);
    let _: Box<dyn Shape> = std::convert::identity(Box::new(1u8));
}

fn in_a_variable(text: String) {
    let picked = pick(&text);
    let _: &str = picked;
}

// Rust coerces the result, since a `&mut T` can't be a `&[u8]`.
fn less_access(mut list: Vec<u8>) {
    let _: &[u8] = pick_mut(&mut list);
}

fn in_a_closure(text: String) {
    let pass = |x| pick(x);
    let _: &str = pass(&text);
}

fn at_one_type(text: String) {
    let _: &String = pick(&text);
}

fn main() {}
