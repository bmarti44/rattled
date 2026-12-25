// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Whether Rust coerces such a call's argument or its result depends on where the type of the pointer, of the `dyn Fn`
// or of the `impl Fn` comes from.

use std::ops::Deref;

struct W(u8);

impl Deref for W {
    type Target = u8;

    fn deref(&self) -> &u8 {
        &self.0
    }
}

static KEPT: W = W(1);

fn pick<T>(x: &T) -> &T {
    println!("{}", size_of::<T>());
    x
}

struct Pointer<T: 'static>(fn(&'static T) -> &'static T);

fn unwritten(w: &W) {
    let f: fn(_) -> _ = pick;
    let _: &u8 = f(w);
}

fn in_a_field() {
    let f = Pointer(pick);
    let _: &u8 = (f.0)(&KEPT);
}

fn in_a_field_of_an_argument(w: &'static W) -> Option<&'static u8> {
    let f = Pointer(pick);
    Some((f.0)(w))
}

fn of_an_unwritten_dyn(w: &W) {
    let f: Box<dyn Fn(&_) -> &_> = Box::new(pick);
    let _: &u8 = f(w);
}

fn of_a_closure_behind_a_dyn(w: &W) {
    let f: &dyn Fn(_) -> _ = &|x| pick(x);
    let _: &u8 = f(w);
}

fn boxed<T: 'static>() -> Box<dyn FnMut(&T) -> &T> {
    Box::new(pick)
}

fn of_a_returned_dyn(w: &W) {
    let _: &u8 = boxed()(w);
}

fn hidden<T: 'static>() -> impl Fn(&T) -> &T {
    pick
}

fn of_a_hidden_function(w: &W) {
    let _: &u8 = hidden()(w);
}

struct Button<T: 'static> {
    run: Box<dyn Fn(&T) -> &T>,
}

fn of_a_dyn_in_a_field(w: &W) {
    let button = Button { run: Box::new(pick) };
    let _: &u8 = (button.run)(w);
}

// Here `T` would be `str`.

fn pass<T: ?Sized>(x: &T) -> &T {
    x
}

struct Unsized<T: ?Sized + 'static>(fn(&T) -> &T);

fn of_an_unsized_parameter(text: String) {
    let _: &str = (Unsized(pass).0)(&text);
}

fn of_a_hidden_unsized_parameter(text: String) {
    let f: &dyn Fn(&_) -> &_ = &pass;
    let _: &str = f(&text);
}

// These are fine.

fn written(w: &W) {
    let f: fn(&W) -> &W = pick;
    let _: &u8 = f(w);
    let f: fn(&u8) -> &u8 = pick;
    let _: &u8 = f(w);
}

fn at_one_type(w: &W) {
    let f: fn(_) -> _ = pick;
    let _: &W = f(w);
    let g: fn(_) -> _ = pick;
    let _: &u8 = g(&w.0);
}

fn with_a_written_argument(w: &W, text: String) {
    let _: &u8 = boxed::<W>()(w);
    let _: &u8 = hidden::<W>()(w);
    let _: &W = hidden()(w);
    let _: &str = (Unsized::<String>(pass).0)(&text);
}

fn in_a_variable(w: &W) {
    let picked = hidden()(w);
    let _: &u8 = picked;
}

fn main() {}
