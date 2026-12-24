// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// When a closure is `FnOnce`. Then a call drops what it holds, and a copy of it starts afresh.

struct Loud(&'static str);

impl Drop for Loud {
    fn drop(&mut self) {
        print!(" -{}", self.0);
    }
}

// Below, a supertrait of a `for<'a>` bound says so.

trait Once<'a>: FnOnce() -> u32 {}
impl<'a, F: FnOnce() -> u32> Once<'a> for F {}

trait OnceWith<'a>: FnOnce(&'a u8) -> u32 {}
impl<'a, F: FnOnce(&'a u8) -> u32> OnceWith<'a> for F {}

trait Always: for<'a> Once<'a> {}
impl<F: for<'a> Once<'a>> Always for F {}

trait Again<'a>: FnMut() -> u32 {}
impl<'a, F: FnMut() -> u32> Again<'a> for F {}

fn keep<F: for<'a> Once<'a> + Copy>(f: F) -> F {
    f
}

fn keep_with<F: for<'a> OnceWith<'a> + Copy>(f: F) -> F {
    f
}

fn keep_always<F: Always + Copy>(f: F) -> F {
    f
}

fn keep_plain<F: FnOnce() -> u32 + Copy>(f: F) -> F {
    f
}

fn keep_again<F: for<'a> Again<'a> + Copy>(f: F) -> F {
    f
}

fn keep_both<F: FnOnce() -> u32 + for<'a> Again<'a> + Copy>(f: F) -> F {
    f
}

fn counted() {
    let mut n = 0u32;
    let mut f = keep(move || { n += 1; n });
    let mut g = keep_with(move |_: &u8| { n += 1; n });
    let mut h = keep_always(move || { n += 1; n });
    let mut i = keep_plain(move || { n += 1; n });
    println!("once: {} {}, {} {}, {} {}, {} {}", f(), f(), g(&1), g(&1), h(), h(), i(), i());

    let mut f = keep_again(move || { n += 1; n });
    let mut g = keep_both(move || { n += 1; n });
    println!("again: {} {}, {} {}", f(), f(), g(), g());
}

// A bound behind a closure or a pointer isn't the callee's.

fn need<F: FnOnce()>(_: &F) {}

fn give<F: FnOnce()>(f: F) -> F {
    f
}

fn same<F>(f: F) -> F {
    f
}

fn through<F>(pass: impl Fn(F) -> F, f: F) -> F {
    pass(f)
}

struct Pointer<F>(fn(F) -> F);
struct Any<T>(T);
struct Asks<F: FnOnce()>(F);

macro_rules! case {
    ($name:literal, $v:ident, $f:expr) => {{
        print!("{}:", $name);
        {
            let $v = Loud("v");
            let f = $f;
            f();
            print!(" called");
        }
        println!();
    }};
}

fn main() {
    counted();

    case!("closure that needs it", v, (|f| { need(&f); f })(move || { let _x = &v; }));
    case!("in a variable", v, { let p = |f| { need(&f); f }; p(move || { let _x = &v; }) });
    case!("closure that calls", v, { let p = |f| give(f); p(move || { let _x = &v; }) });
    case!("reference to that", v, { let p = |f| give(f); (&p)(move || { let _x = &v; }) });
    case!("passed closure", v, through(|f| give(f), move || { let _x = &v; }));
    case!("pointer", v, { let p: fn(_) -> _ = give; p(move || { let _x = &v; }) });
    case!("pointer, later need", v, { let p: fn(_) -> _ = same; let f = p(move || { let _x = &v; }); need(&f); f });
    case!("pointer in a field", v, { let p = Pointer(give); (p.0)(move || { let _x = &v; }) });
    case!("pointer in an option", v, { let p: Option<fn(_) -> _> = Some(give); p.unwrap()(move || { let _x = &v; }) });
    case!("function with no bound, twice", v, { let p = [same, same]; let f = p[0](move || { let _x = &v; }); need(&f); f });
    case!("one of two", v, { let p = [give, same]; p[0](move || { let _x = &v; }) });

    case!("function", v, give(move || { let _x = &v; }));
    case!("function in a variable", v, { let p = give; p(move || { let _x = &v; }) });
    case!("function in an array", v, { let p = [give]; p[0](move || { let _x = &v; }) });
    case!("function twice in an array", v, { let p = [give, give]; p[1](move || { let _x = &v; }) });
    case!("one function twice", v, (if v.0 == "v" { give } else { give })(move || { let _x = &v; }));
    case!("function in a field", v, { let p = Any(give); (p.0)(move || { let _x = &v; }) });
    case!("constructor in a variable", v, { let p = Some; p(move || { let _x = &v; }).unwrap() });
    case!("constructor in a field", v, { let p = Any(Any); (p.0)(move || { let _x = &v; }).0 });
    case!("constructor that asks", v, { let p = Asks; p(move || { let _x = &v; }).0 });
}
