// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// An expected type tells only a type parameter that is in the callee's result and in a parameter's type. So it
// decides whether an argument or the result is coerced, and at which type a generic function runs.

#![allow(unused)]

use std::collections::HashMap;
use std::ops::Deref;

#[derive(Clone, Copy)]
struct W(u8);

impl Deref for W {
    type Target = u8;
    fn deref(&self) -> &u8 {
        print!(" deref");
        &self.0
    }
}

static KEPT: W = W(1);

trait Name {
    fn name() -> String;
}

macro_rules! names {
    ($($t:ident)*) => { $(impl Name for $t { fn name() -> String { stringify!($t).into() } })* };
}
names!(u8 String W);

impl<T: Name> Name for &T {
    fn name() -> String {
        format!("&{}", T::name())
    }
}

impl<T: Name> Name for &[T] {
    fn name() -> String {
        format!("&[{}]", T::name())
    }
}

impl<T: Name, const N: usize> Name for [T; N] {
    fn name() -> String {
        format!("[{}; {N}]", T::name())
    }
}

fn say<T: Name>() {
    print!(" {}", T::name());
}

fn pick<T: Name>(x: &T) -> &T {
    say::<T>();
    x
}

fn value<T: Name>(x: T) -> T {
    say::<T>();
    x
}

fn with_number<T: Name>(x: &T) -> (&T, u8) {
    say::<T>();
    (x, 1)
}

fn or_else<'a, T: Name>(x: &'a T, other: impl Fn() -> &'a T) -> &'a T {
    say::<T>();
    other()
}

// Only what a closure returns names `R`.

struct Hold<T>(T);

impl<'a> Deref for Hold<&'a W> {
    type Target = Hold<&'a u8>;
    fn deref(&self) -> &Hold<&'a u8> {
        print!(" hold");
        let W(it) = self.0;
        Box::leak(Box::new(Hold(it)))
    }
}

fn apply<R>(f: impl FnOnce() -> R) -> R {
    f()
}

fn hold<R>(f: impl FnOnce() -> R) -> Hold<R> {
    Hold(f())
}

struct Holder<T>(T);

impl<T> Holder<T> {
    fn map<R>(self, f: impl FnOnce(T) -> R) -> Hold<R> {
        Hold(f(self.0))
    }

    fn give<'a, R: Name>(&self, x: &'a R) -> &'a R {
        say::<R>();
        x
    }

}

// An associated type of an open type tells nothing. One that a known impl fixes does.

trait Same {
    type Out;
    fn same(x: &Self) -> &Self::Out;
}

impl<T: Name> Same for T {
    type Out = T;
    fn same(x: &T) -> &T {
        say::<T>();
        x
    }
}

trait Make {
    type Out;
    fn make(x: Self::Out) -> Self::Out;
}

struct Maker<T>(T);

impl<T: Name> Make for Maker<T> {
    type Out = T;
    fn make(x: T) -> T {
        say::<T>();
        x
    }
}

// What stands beside the parameter doesn't matter.

struct Two<T, U>(T, U);

fn beside<'a, T: Name>(x: &'a T) -> (&'a T, impl Fn() + use<'a, T>) {
    say::<T>();
    (x, || ())
}

fn beside_lent<'a, T: Name>(x: &'a T) -> &'a Two<&'a T, impl Fn() + use<'a, T>> {
    say::<T>();
    Box::leak(Box::new(Two(x, || ())))
}

struct Pointer<T: 'static>(fn(&'static T) -> &'static T);

// Without a `?Sized`, `T` is never a `str` or a `[u8]`.

struct Arena;

impl Arena {
    fn alloc<T: Name>(&self, x: T) -> &mut T {
        say::<T>();
        Box::leak(Box::new(x))
    }
}

fn leak<T: Name>(x: T) -> &'static T {
    say::<T>();
    Box::leak(Box::new(x))
}

fn get<T: Name>(list: &[T], index: usize) -> &T {
    say::<T>();
    &list[index]
}

macro_rules! case {
    ($name:literal, $($body:tt)*) => {{
        print!("{}:", $name);
        { $($body)* }
        println!();
    }};
}

fn main() {
    let w = W(3);

    println!("The argument is coerced");
    case!("function", let _: &u8 = pick(&w););
    case!("method", let _: &u8 = Holder(1).give(&w););
    case!("method's path", let _: &u8 = Holder::<u8>::give(&Holder(1), &w););
    case!("tuple", let _: (&u8, u8) = with_number(&w););
    case!("argument", value::<&u8>(pick(&w)););
    case!("returned", fn give(w: &W) -> &u8 { pick(w) } give(&w););
    case!("constructor", let _: Option<&u8> = Some(pick(&w)););
    case!("open number", let n = 5; let _ = [&n, pick(&w)];);
    case!("beside a closure", let _: &u8 = or_else(&w, || &5););
    case!("map_or", let _: &u8 = Some(&w).map_or(&5, |x| pick(x)););
    case!("function in a variable", let f = pick; let _: &u8 = f(&w););
    case!("function in an array", let f = [pick]; let _: &u8 = f[0](&w););
    case!("known impl", let _: &u8 = <Maker<_>>::make(&w););
    case!("beside `impl Trait`", let _: (&u8, _) = beside(&w););
    case!("beside `impl Trait`, lent", let _: &Two<&u8, _> = beside_lent(&w););

    println!("The result is coerced");
    case!("apply", let _: &u8 = apply(|| pick(&w)););
    case!("hold", let _: &Hold<&u8> = &hold(|| pick(&w)););
    case!("method hold", let _: &Hold<&u8> = &Holder(&w).map(|x| pick(x)););
    case!("map_or_else", let _: &u8 = Some(&w).map_or_else(|| pick(&w), |x| pick(x)););
    case!("closure", let _: &u8 = (|x| pick(x))(&w););
    case!("closure, argument", value::<&u8>((|x| pick(x))(&w)););
    case!("closure, array", let _: &[u8] = (|x| pick(x))(&[1u8, 2]););
    case!("closure in a variable", let f = |x| pick(x); let _: &u8 = f(&w););
    case!("closure that returns its argument", let f = |x| x; let _: &u8 = f(&w););
    case!("associated type", let _: &u8 = Same::same(&w););

    println!("The result is coerced, since the parameter has a size");
    case!("insert", let mut slot = None; let it: &mut [u8] = slot.insert(vec![1]); print!(" {}", it.len()););
    case!("or_insert", let mut map = HashMap::new(); let it: &mut [u8] = map.entry(1).or_insert(vec![1]); print!(" {}", it.len()););
    case!("arena", let _: &mut [u8] = Arena.alloc([0u8; 4]););
    case!("leak", let _: &'static str = leak(String::from("a")););
    case!("get", let _: &str = get(&[String::from("a")], 0););
    case!("get a `dyn`", let _: &dyn Fn() = Some(&|| ()).unwrap(););

    println!("A pointer whose type is known or decides nothing");
    case!("written", let f: fn(&W) -> &W = pick; let _: &u8 = f(&w););
    case!("written the other way", let f: fn(&u8) -> &u8 = pick; let _: &u8 = f(&w););
    case!("open, same type", let f: fn(_) -> _ = pick; let _: &W = f(&w););
    case!("field, same type", let f = Pointer(pick); let _: &W = (f.0)(&KEPT););
    case!("field, written", let f = Pointer::<W>(pick); let _: &u8 = (f.0)(&KEPT););
}
