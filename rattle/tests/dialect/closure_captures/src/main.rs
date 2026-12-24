// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A closure captures what its patterns compare, and not what a `_` stands for.

#![allow(unproved_code)]

struct Loud(&'static str);

impl Drop for Loud {
    fn drop(&mut self) {
        print!(" -{}", self.0);
    }
}

fn never(o: Option<Loud>) {
    let f = move || match o { _ | None => {} };
    f();
    print!(" after");
    drop(f);
    print!(" dropped");
}

fn all_values(n: (Loud, u8)) {
    let f = move || match n.1 { 0..=255 => {} };
    f();
    print!(" after");
    drop(f);
    print!(" dropped");
}

fn all_of_box(n: Box<(Loud, u8)>) {
    let f = move || match n.1 { 0..=255 => {} };
    f();
    print!(" after");
    drop(f);
    print!(" dropped");
}

fn never_binds(o: Loud) {
    let f = move || { let _ = o; };
    f();
    print!(" after");
    drop(f);
    print!(" dropped");
}

fn or_wild(o: Loud, p: (Loud, u8)) {
    let f = move || match o { _ | _ => {} };
    f();
    print!(" after");
    drop(f);
    print!(" dropped");
    let f = move || { let (_, _) = p; };
    f();
    print!(" after2");
}

fn wild_deref(l: Loud, r: (&Loud, Loud)) {
    let f = move || { let _ = *r.0; let _x = &l; };
    f();
    print!(" after");
    drop(f);
    print!(" dropped");
}

fn wild_raw(l: Loud, r: (*const Loud, Loud)) {
    let f = move || { unsafe { let _ = *r.0; } let _x = &l; };
    f();
    print!(" after");
    drop(f);
    print!(" dropped");
}

fn parts(one: (Loud, Option<u8>), two: (Loud, u8)) {
    let f = move || match one { (_, _ | None) => {} };
    f();
    drop(f);
    print!(" one");
    let f = move || { let (_, 0..=255) = two; };
    f();
    drop(f);
    print!(" two");
}

fn order(a: (&u8, Loud), b: Loud) {
    let f = move || { let _ = *a.0; let _x = &b; let _y = (a.0, &a.1); };
    f();
    drop(f);
}

fn order_through_raw(a: (*const u8, Loud), b: Loud) {
    let f = move || { unsafe { let _ = *a.0; } let _x = &b; let _y = (a.0, &a.1); };
    f();
    drop(f);
}

/// It borrows what the reference leads to, and not the parameter.
fn of_a_slice(all: &mut [u8]) -> impl Fn() -> bool {
    || match *all { [] | [_, ..] => true }
}

fn never_by_if_let(o: Loud, p: (Loud, u8)) {
    let f = move || if let _ = o {};
    f();
    print!(" after");
    drop(f);
    print!(" dropped");
    let f = move || if let (_, 1) = p {};
    f();
    drop(f);
    print!(" dropped too");
    let f = move || while let (_, _) = p { break };
    f();
}

fn compared_by_if_let(o: Option<Loud>) {
    let f = move || if let Some(_) = o {};
    f();
    print!(" after");
    drop(f);
    print!(" dropped");
}

/// `[..]` compares nothing, so the closure borrows nothing.
fn all_of_a_slice(all: &mut [u8]) {
    let by_match = move || match *all { [..] => () };
    let by_let = move || { let [..] = *all; };
    by_match();
    by_let();
    all[0] = 0;
}

fn boxed() -> Box<[Loud]> { vec![Loud("a"), Loud("b")].into_boxed_slice() }

macro_rules! of_a_box {
    ($name:literal, |$all:ident| $f:expr) => {{
        print!("{}:", $name);
        {
            let $all = boxed();
            let f = $f;
            f();
            drop(f);
            print!(" dropped");
        }
        println!();
    }};
}

fn main() {
    let mut all = [1, 2];
    all_of_a_slice(&mut all);
    println!("all of a slice: {all:?}");
    of_a_box!("rest", |b| move || match *b { [..] => () });
    of_a_box!("wild", |b| move || match *b { _ => () });
    of_a_box!("let rest", |b| move || { let [..] = *b; });
    of_a_box!("rest or none", |b| move || match *b { [..] | [] => () });
    of_a_box!("rest by reference", |b| move || match &*b { [..] => () });
    of_a_box!("none or rest", |b| move || match *b { [] => (), [..] => () });
    of_a_box!("some or wild", |b| move || match *b { [_, ..] => (), _ => () });
    of_a_box!("guard", |b| move || match *b { [..] if true => (), _ => () });
    of_a_box!("if let", |b| move || if let [..] = *b {});
    print!("never:"); never(Some(Loud("o"))); println!();
    print!("all_values:"); all_values((Loud("n"), 1)); println!();
    print!("all_of_box:"); all_of_box(Box::new((Loud("n"), 1))); println!();
    print!("never_binds:"); never_binds(Loud("o")); println!();
    print!("or_wild:"); or_wild(Loud("o"), (Loud("p"), 1)); println!();
    print!("never_by_if_let:"); never_by_if_let(Loud("o"), (Loud("p"), 1)); println!();
    print!("compared_by_if_let:"); compared_by_if_let(Some(Loud("o"))); println!();
    print!("wild_deref:"); { let x = Loud("x"); wild_deref(Loud("l"), (&x, Loud("r"))); } println!();
    print!("wild_raw:"); { let x = Loud("x"); wild_raw(Loud("l"), (&x, Loud("r"))); } println!();
    print!("parts:"); parts((Loud("a"), None), (Loud("b"), 1)); println!();
    println!("slice: {}", of_a_slice(&mut [1])());
    print!("order:"); order((&1, Loud("a")), Loud("b")); println!();
    print!("order through raw:"); order_through_raw((&1, Loud("a")), Loud("b")); println!();
}
