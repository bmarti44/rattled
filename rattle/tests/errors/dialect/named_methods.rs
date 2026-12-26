// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Rust accepts the first five. Here the methods of `str`, `[T]` and `Path` are in an `impl<'a>`, so such a method's name
// has one lifetime, and a `dyn` that takes any lifetime can't be made from it. Rust refuses the sixth for that reason.

use std::path::Path;

struct Lent<'a>(&'a u8);

impl<'a> Lent<'a> {
    fn get(self) -> &'a u8 {
        self.0
    }
}

fn of_text() {
    let _: Box<dyn Fn(&str) -> &str> = Box::new(str::trim);
    let _: &dyn Fn(&str) -> usize = &str::len;
}

fn of_lists() {
    let _: Box<dyn Fn(&[u8]) -> Option<&u8>> = Box::new(<[u8]>::first);
    let _: Box<dyn Fn(&mut [u8])> = Box::new(<[u8]>::sort);
}

fn of_paths() {
    let _: Box<dyn Fn(&Path) -> bool> = Box::new(Path::is_absolute);
}

fn of_your_own() {
    let _: Box<dyn for<'r> Fn(Lent<'r>) -> &'r u8> = Box::new(Lent::get);
}

// These are fine.

fn measured<F: Fn(&str) -> &str>(measure: F) -> usize {
    measure(" a ").len()
}

fn other_ways() {
    let _: Box<dyn Fn(&str) -> &str> = Box::new(|x| str::trim(x));
    let _: Box<dyn Fn(&[u8]) -> Option<&u8>> = Box::new(|x| <[u8]>::first(x));
    let trim: fn(&str) -> &str = str::trim;
    let _: Box<dyn Fn(&str) -> &str> = Box::new(trim);
    let _: Box<dyn Fn(&String) -> &str> = Box::new(String::as_str);
    measured(str::trim);
}

fn main() {}
