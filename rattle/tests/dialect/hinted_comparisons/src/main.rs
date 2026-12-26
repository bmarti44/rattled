// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// What a comparison tells its right operand, and where it waits for a type that later code decides. `W` and `B`
// dereference, so a coercion shows, and each generic function prints the type that it runs at.

#![allow(unused_assignments)]

use std::cmp::Ordering;
use std::ops::Deref;
use std::path::Path;
use std::rc::Rc;
use std::sync::Arc;

macro_rules! case {
    ($name:literal, $($body:tt)*) => {{
        print!("{}:", $name);
        { $($body)* }
        println!();
    }};
}

trait Name {
    fn name() -> String;
}

macro_rules! names {
    ($($ty:ident)*) => { $(impl Name for $ty { fn name() -> String { stringify!($ty).to_string() } })* };
}
names!(u8 i32 str String W A B);

impl<T: Name> Name for [T] {
    fn name() -> String { format!("[{}]", T::name()) }
}

impl<T: Name, const N: usize> Name for [T; N] {
    fn name() -> String { format!("[{}; {N}]", T::name()) }
}

impl<T: Name> Name for Vec<T> {
    fn name() -> String { format!("Vec<{}>", T::name()) }
}

impl<T: Name + ?Sized> Name for &T {
    fn name() -> String { format!("&{}", T::name()) }
}

#[derive(Clone, Copy)]
struct W(u8);

impl Deref for W {
    type Target = u8;
    fn deref(&self) -> &u8 {
        print!(" deref");
        &self.0
    }
}

// An `A` equals and is ordered against a `B`, and a `B` dereferences to an `A`.

#[derive(Clone, Copy, PartialEq, PartialOrd)]
struct A(u8);

#[derive(Clone, Copy)]
struct B(A);

impl Deref for B {
    type Target = A;
    fn deref(&self) -> &A {
        print!(" deref");
        &self.0
    }
}

impl PartialEq<B> for A {
    fn eq(&self, _: &B) -> bool {
        print!(" A==B");
        true
    }
}

impl PartialOrd<B> for A {
    fn partial_cmp(&self, _: &B) -> Option<std::cmp::Ordering> {
        print!(" A<B");
        None
    }
}

// It equals a `Q`, and also a `u8`, but its order is only its own.
#[derive(PartialEq, PartialOrd)]
struct Q<'a>(&'a u8);

impl PartialEq<u8> for Q<'_> {
    fn eq(&self, _: &u8) -> bool {
        false
    }
}

#[derive(Clone, Copy)]
struct G<T>(T);

impl<T: Name, U: Name> PartialEq<G<U>> for G<T> {
    fn eq(&self, _: &G<U>) -> bool {
        print!(" {}=={}", T::name(), U::name());
        true
    }
}

// A `Box<str>` equals a `Box<L>` too.
#[derive(Default)]
struct L;

impl From<&str> for Box<L> {
    fn from(_: &str) -> Box<L> {
        Box::new(L)
    }
}

impl PartialEq for L {
    fn eq(&self, _: &L) -> bool {
        print!(" L==L");
        true
    }
}

impl PartialOrd for L {
    fn partial_cmp(&self, _: &L) -> Option<Ordering> {
        print!(" L<L");
        None
    }
}

impl PartialEq<Box<L>> for Box<str> {
    fn eq(&self, _: &Box<L>) -> bool {
        print!(" str==L");
        true
    }
}

fn pick<T: Name + ?Sized>(x: &T) -> &T {
    print!(" {}", T::name());
    x
}

fn same<T: Name>(x: T) -> T {
    print!(" {}", T::name());
    x
}

fn sized<T>(x: T) -> T {
    print!(" {}", size_of::<T>());
    x
}

fn told() {
    let (w, text, list) = (W(1), String::from("a"), vec![1u8]);
    case!("reference", let _ = &5u8 < pick(&w););
    case!("two references", let _ = &&5u8 < &pick(&w););
    case!("array", let _ = [&5u8] < [pick(&w)];);
    case!("list", let _ = vec![&5u8] < vec![pick(&w)];);
    case!("option", let _ = Some(&5u8) < Some(pick(&w)););
    case!("tuple", let _ = (&5u8, 1) < (pick(&w), 1););
    case!("struct", let _ = Q(&5u8) < Q(pick(&w)););
    case!("text", let _ = "a" < sized(&text););
    case!("slice", let _ = &list[..] < sized(&list););
    case!("bytes", let _ = &list[..] < sized(b"m"););
    case!("number", let _ = 5u8 < *pick(&*w););
    case!("equality", let _ = &5u8 == pick(&*w););
    case!("equality of options", let _ = Some(&5u8) == Some(pick(&w)););
    case!("open number in an array", let _ = [&5] < [pick(&w)];);
    case!("open number in an option", let _ = Some(&5) < Some(pick(&w)););
    case!("order of two types", let _ = &A(1) < pick(&B(A(1))););
}

fn later() {
    case!("later order", let f = |x, y| x < y; f(&A(1), &B(A(2))););
    case!("later equality", let f = |x, y| x == y; f(&A(1), &B(A(2))););
    case!("later order of values", let f = |x, y| x < y; f(A(1), B(A(2))););
    case!("later numbers", let f = |x, y| x < y; f(same(1), same(2u8)););
    case!("later element", let mut z = Vec::new(); let _ = vec![G(1u8)] == z; z.push(G(same(1))););
    case!("later element on the left", let mut z = Vec::new(); let _ = z == vec![G(1u8)]; z.push(G(same(1))););
    case!("later text", let mut z = Vec::new(); let _ = vec![String::new()] == z; z.push("a"); print!(" {}", z.len()););
    case!("later text on the left", let mut z = Vec::new(); let _ = z == vec![String::new()]; z.push("a"); print!(" {}", z.len()););
    case!("later array", let mut z = Vec::new(); let _ = vec![&[1u8][..]] == z; z.push(pick(&[1u8])););
    case!("later number", let mut z = Vec::new(); let _ = vec![1u8] == z; z.push(same(1)););
}

fn literals() {
    case!("list's literal", let _ = vec![G(1u8)] == vec![G(same(1))];);
    case!("array's literal", let _ = [G(1u8)] == [G(same(1))];);
    case!("option's literal", let _ = Some(G(1u8)) == Some(G(same(1))););
    case!("number", let (a, b) = ([1u8, 2], [1, 2]); let _ = a == b; print!(" {}", b[0].count_zeros()););
}

// An `Arc<Path>`, an `Rc<str>` and a `Box<[u8]>` compare only with their own type, so each tells the other side's.
fn pointers() {
    let path: Arc<Path> = Arc::from(Path::new("b"));
    let text: Rc<str> = Rc::from("b");
    let list: Box<[u8]> = Box::from([2]);
    case!("path", print!(" {} {}", path < Arc::from(Path::new("c")), path == Arc::from(Path::new("b"))););
    case!("shared text", print!(" {} {}", text < "c".into(), text == Default::default()););
    case!("boxed list", print!(" {} {}", list < Box::from([3]), list == [2u8].into_iter().collect()););
    case!("references", print!(" {} {}", &path < &Arc::from(Path::new("a")), &text == &Rc::from("b")););
    case!("path on the right", print!(" {} {}", Arc::from(Path::new("a")) < path, Arc::from(Path::new("a")) == path););
    case!("text on the right", print!(" {} {}", Rc::from("a") < text, &Rc::from("b") == &text););
    case!("lists of text", print!(" {} {}", vec![Rc::from("a")] < vec![text.clone()], [Rc::from("b")] == [text.clone()]););
    case!("later pointer", let x = Box::from("a"); let _ = Box::<str>::from("a") == x; let _: Box<L> = x;);
    case!("later pointer on the left", let x = Box::from("a"); let _ = x == Box::new(L); let _: Box<str> = x;);
    case!("later pointers on the left", let x = vec![Box::from("a")]; let _ = &x == &vec![Box::new(L)]; let _: Vec<Box<str>> = x;);
    case!("later pointer to a struct", let x = Box::from("a"); let _ = x == Box::new(L); let _: Box<L> = x;);
    case!("later empty pointer", let x = Box::default(); let _ = x == Box::new(L); let _ = &x < &Box::new(L); let _: Box<L> = x;);
    case!("written pointer", let text: Box<str> = "b".into(); let x = Box::<str>::from("b"); print!(" {}", x == text); let _ = x == Box::new(L););
}

macro_rules! compared {
    ($first:expr, $second:expr) => {
        let (equal, less) = (|a, b| a == b, |a, b| a < b);
        print!(" {} {}", equal($first, $second), less($first, $second));
    };
}

// A closure's parameters get their types from its call, or from the method that takes it.
fn closures() {
    let (first, second): (Arc<Path>, Arc<Path>) = (Arc::from(Path::new("a")), Arc::from(Path::new("b")));
    case!("numbers", compared!(1u8, 2); compared!(1, 2););
    case!("texts", compared!("a", "b"); compared!(String::from("a"), String::from("b")););
    case!("typed paths", compared!(first.clone(), second.clone()););
    case!("path in a closure", let equal = |a: Arc<Path>, b: Arc<Path>| a == b; print!(" {}", equal(first.clone(), Arc::from(Path::new("a")))););
    case!("array for a list", let list: Arc<[u8]> = Arc::from([1]); print!(" {}", list < Arc::from([2])););

    let order = |equal, less| if equal { Ordering::Equal } else if less { Ordering::Less } else { Ordering::Greater };
    let mut paths = vec![second.clone(), first.clone(), second.clone()];
    paths.sort_by(|a, b| order(a == b, a < b));
    paths.dedup_by(|a, b| a == b);
    case!("methods on paths", print!(" {} {:?} {:?}", paths.len(), paths.iter().position(|it| *it == second), paths.iter().max_by(|a, b| order(a == b, a < b))););
    let mut texts = vec!["b".to_string(), "a".to_string(), "b".to_string()];
    texts.sort_by(|a, b| order(a == b, a < b));
    texts.dedup_by(|a, b| a == b);
    case!("methods on texts", print!(" {} {:?} {:?}", texts.len(), texts.iter().position(|it| it == "b"), texts.iter().max_by(|a, b| order(a == b, a < b))););
}

fn main() {
    told();
    later();
    literals();
    pointers();
    closures();
}
