// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Whether a closure is only `FnOnce`, by when its captures are dropped. The call traits that the callee asks of the
//! generic parameter it gets the closure for decide that, or those that a literal's type asks for. Else its body does.

#![allow(unproved_code)]

use std::cell::RefCell;

struct Loud(&'static str);
impl Drop for Loud {
    fn drop(&mut self) { print!(" -{}", self.0); }
}

struct Pair<A, B>(A, B);
struct Named<F> { f: F, n: u8 }
struct Bound<F: FnOnce()>(F);
enum Maybe<F> { Yes(F), No }

fn give<T: FnOnce()>(f: Option<T>) -> Option<T> { f }
fn give_box<T: FnOnce()>(f: Box<T>) -> Box<T> { f }
fn give_vec<T: FnOnce()>(f: Vec<T>) -> Vec<T> { f }
fn give_one<T: FnOnce()>(f: T) -> T { f }
fn give_two<T: FnOnce()>(f: Option<Option<T>>) -> Option<T> { f.unwrap() }
fn give_tuple<T: FnOnce()>(f: (T, u8)) -> T { f.0 }
fn give_last<T: FnOnce()>(f: (u8, T)) -> T { f.1 }
fn give_array<T: FnOnce()>(f: [T; 1]) -> T { let [f] = f; f }
fn give_nested<T: FnOnce()>(f: (Option<T>, u8)) -> T { f.0.unwrap() }
fn give_reference<T: FnOnce()>(_f: &T) {}
fn give_some_reference<T: FnOnce()>(f: Option<&T>) -> Option<&T> { f }
fn give_pair<T: FnOnce()>(f: Pair<T, u8>) -> T { f.0 }
fn give_named<T: FnOnce()>(f: Named<T>) -> T { f.f }
fn give_bound<T: FnOnce()>(f: Bound<T>) -> T { f.0 }
fn give_maybe<T: FnOnce()>(f: Maybe<T>) -> T { match f { Maybe::Yes(f) => f, Maybe::No => loop {} } }
fn give_result<T: FnOnce()>(f: Result<T, u8>) -> T { match f { Ok(f) => f, Err(_) => loop {} } }
fn wrap<T>(t: T) -> Option<T> { Some(t) }
fn same<T>(t: T) -> T { t }
fn two<A: Copy, T>(_a: A, t: T) -> Option<T> { Some(t) }
fn iter_two<A: Iterator, T>(_a: A, t: T) -> Option<T> { Some(t) }
fn once<T: FnOnce()>(t: T) -> Option<T> { Some(t) }
fn anything<T: 'static>(t: T) -> Option<T> { Some(t) }
struct Maker;
impl Maker { fn make<T>(&self, t: T) -> Option<T> { Some(t) } }
struct Holder<T>(T);
impl<T> Holder<T> { fn new(t: T) -> Holder<T> { Holder(t) } fn get(self) -> T { self.0 } }
struct Once<T>(T);
impl<T: FnOnce()> Once<T> { fn new(t: T) -> Once<T> { Once(t) } fn get(self) -> T { self.0 } }
trait Go: FnOnce() {}
impl<T: FnOnce()> Go for T {}
fn give_go<T: Go>(f: T) -> T { f }
fn give_going<T: Go>(f: Option<T>) -> Option<T> { f }
fn give_impl(f: impl FnOnce()) { f() }
struct Tagged<T: Copy, F>(T, F);
fn give_tagged<F: FnOnce()>(f: Tagged<u8, F>) -> F { f.1 }
macro_rules! given {
    ($v:ident) => { give(Some(move || { let _x = &$v; })).unwrap() };
}
fn give_holder<T: FnOnce()>(f: Holder<T>) -> T { f.get() }

fn queue<F: FnOnce()>() -> Vec<F> { Vec::new() }
fn need<F: FnOnce()>(_: &Vec<F>) {}
fn needs<F: FnOnce()>(_: &F) {}
fn none<F: FnOnce()>() -> Option<F> { None }
fn one<F: FnOnce()>() -> F { loop {} }
fn pass<F>(_: Option<F>, f: F) -> F { f }
struct Jobs<F> { all: Vec<F> }
impl<F: FnOnce()> Jobs<F> { fn new() -> Self { Jobs { all: Vec::new() } } }
impl<F> Jobs<F> {
    fn add(&mut self, f: F) { self.all.push(f) }
    fn with(mut self, f: F) -> Self { self.all.push(f); self }
}
struct BoundAll<F: FnOnce()> { all: Vec<F> }
fn made<F: FnOnce(), G: FnOnce() -> F>(g: G) -> F { g() }
fn made_tuple<F: FnOnce(), G: FnOnce() -> (F, u8)>(g: G) -> F { g().0 }
fn made_some<F: FnOnce(), G: FnOnce() -> Option<F>>(g: G) -> F { g().unwrap() }
fn made_free<F, G: FnOnce() -> F>(g: G) -> F { g() }
fn made_first<F, G: FnOnce() -> F>(g: G, _: Option<F>) -> F where F: FnOnce() { g() }
trait OfTrait<F: FnOnce()> { fn put(&self, f: F) -> F; }
impl<F: FnOnce()> OfTrait<F> for u8 { fn put(&self, f: F) -> F { f } }
trait OfMethod { fn put_one<F: FnOnce()>(&self, f: F) -> F; }
impl OfMethod for u8 { fn put_one<F: FnOnce()>(&self, f: F) -> F { f } }
fn told() -> impl FnOnce() { let v = Loud("v"); move || { let _x = &v; } }
fn told_by_return() -> impl FnOnce() { let v = Loud("v"); return move || { let _x = &v; }; }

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

fn returned(v: Loud) -> Option<impl FnOnce()> {
    return give(Some(move || { let _x = &v; }));
}

// A `let` with no value changes how a function in a variable is called, so these are functions of their own.

fn beside_a_bare_let() {
    let g = wrap;
    let v = Loud("v");
    let unrelated: u8;
    let f = give(g(move || { let _x = &v; })).unwrap();
    f();
    print!(" called");
    f();
    print!(" again");
    unrelated = 1;
    let _ = unrelated;
}

fn bound_beside_a_bare_let() {
    let g = give_one;
    let v = Loud("v");
    let unrelated: u8;
    let f = g(move || { let _x = &v; });
    f();
    print!(" called");
    unrelated = 1;
    let _ = unrelated;
}

fn main() {
    let flag = std::env::args().count() < 100;
    case!("some", v, give(Some(move || { let _x = &v; })).unwrap());
    case!("direct", v, give_one(move || { let _x = &v; }));
    case!("parentheses", v, give_one((move || { let _x = &v; })));
    case!("block", v, give_one({ move || { let _x = &v; } }));
    case!("block with statement", v, give_one({ let _n = 1; move || { let _x = &v; } }));
    case!("unsafe block", v, give_one(unsafe { move || { let _x = &v; } }));
    case!("some of block", v, give(Some({ move || { let _x = &v; } })).unwrap());
    case!("if", v, give_one(if flag { move || { let _x = &v; } } else { loop {} }));
    case!("else", v, give_one(if !flag { loop {} } else { move || { let _x = &v; } }));
    case!("match", v, give_one(match flag { true => move || { let _x = &v; }, false => loop {} }));
    case!("some of if", v, give(Some(if flag { move || { let _x = &v; } } else { loop {} })).unwrap());
    case!("if of some", v, give(if flag { Some(move || { let _x = &v; }) } else { None }).unwrap());
    case!("labeled block", v, give_one('a: { if !flag { break 'a loop {} } move || { let _x = &v; } }));
    case!("break of block", v, give_one('a: { break 'a move || { let _x = &v; } }));
    case!("break of loop", v, give_one(loop { break move || { let _x = &v; } }));
    case!("box", v, give_box(Box::new(move || { let _x = &v; })));
    case!("vec", v, give_vec(vec![move || { let _x = &v; }]).pop().unwrap());
    case!("some of some", v, give_two(Some(Some(move || { let _x = &v; }))).unwrap());
    case!("tuple", v, give_tuple((move || { let _x = &v; }, 1)));
    case!("tuple, last", v, { let t = give_last((1, move || { let _x = &v; })); t });
    case!("tuple in some", v, give_tuple(Some((move || { let _x = &v; }, 1)).unwrap()));
    case!("tuple of parentheses", v, give_tuple(((move || { let _x = &v; }), 1)));
    case!("array", v, give_array([move || { let _x = &v; }]));
    case!("array of two", v, { let [f, _g] = [Some(move || { let _x = &v; }), None]; give(f).unwrap() });
    case!("some in a tuple", v, give_nested((Some(move || { let _x = &v; }), 1)));
    case!("tuple of a block", v, give_tuple(({ move || { let _x = &v; } }, 1)));
    case!("tuple struct", v, give_pair(Pair(move || { let _x = &v; }, 1)));
    case!("named struct", v, give_named(Named { f: move || { let _x = &v; }, n: 1 }));
    case!("struct with bound", v, give_bound(Bound(move || { let _x = &v; })));
    case!("enum", v, give_maybe(Maybe::Yes(move || { let _x = &v; })));
    case!("ok", v, give_result(Ok(move || { let _x = &v; })));
    case!("own function", v, give(wrap(move || { let _x = &v; })).unwrap());
    case!("same", v, give_one(same(move || { let _x = &v; })));
    case!("bound of another", v, give(two(1u8, move || { let _x = &v; })).unwrap());
    case!("library bound of another", v, give(iter_two(0..1, move || { let _x = &v; })).unwrap());
    case!("bound of its own", v, give(once(move || { let _x = &v; })).unwrap());
    case!("lifetime bound", v, give(anything(move || { let _x = &v; })).unwrap());
    case!("method", v, give(Maker.make(move || { let _x = &v; })).unwrap());
    case!("new", v, give_holder(Holder::new(move || { let _x = &v; })));
    case!("no bound", v, wrap(move || { let _x = &v; }).unwrap());
    case!("later", v, { let f = move || { let _x = &v; }; give(Some(f)).unwrap() });
    case!("typed let", v, { let f: Option<_> = Some(move || { let _x = &v; }); give(f).unwrap() });
    case!("receiver", v, give(Some(move || { let _x = &v; }).take()).unwrap());
    case!("map", v, give(Some(1).map(|_| move || { let _x = &v; })).unwrap());
    case!("returned", v, returned(v).unwrap());
    case!("bound of an impl", v, Once::new(move || { let _x = &v; }).get());
    case!("supertrait", v, give_go(move || { let _x = &v; }));
    case!("some for a supertrait", v, give_going(Some(move || { let _x = &v; })).unwrap());
    case!("bound of another field", v, give_tagged(Tagged(1, move || { let _x = &v; })));
    case!("labeled block in some", v, give(Some('a: { if !flag { break 'a loop {} } move || { let _x = &v; } })).unwrap());
    case!("written by a macro", v, given!(v));
    case!("function in a variable", v, { let g = give_one; g(move || { let _x = &v; }) });
    case!("function in a field", v, { let g = (give_one, 1); (g.0)(move || { let _x = &v; }) });
    case!("function in parentheses", v, (give_one)(move || { let _x = &v; }));
    case!("function through same", v, same(give_one)(move || { let _x = &v; }));
    case!("function by a branch", v, (if true { give_one } else { give_one })(move || { let _x = &v; }));
    case!("own function in a field", v, { let g = (wrap, 1); give((g.0)(move || { let _x = &v; })).unwrap() });
    case!("own function by reference", v, { let g = &wrap; give(g(move || { let _x = &v; })).unwrap() });
    case!("push to a queue", v, { let mut all = queue(); all.push(move || { let _x = &v; }); all.pop().unwrap() });
    case!("push after a need", v, { let mut all = Vec::new(); need(&all); all.push(move || { let _x = &v; }); all.pop().unwrap() });
    case!("need after the push", v, { let mut all = Vec::new(); all.push(move || { let _x = &v; }); need(&all); all.pop().unwrap() });
    case!("insert in a slot", v, { let mut o = none(); o.insert(move || { let _x = &v; }); o.unwrap() });
    case!("assigned to a slot", v, { let mut o = none(); o = Some(move || { let _x = &v; }); o.unwrap() });
    case!("replace in a slot", v, { let mut o = none(); o.replace(move || { let _x = &v; }); o.unwrap() });
    case!("jobs", v, { let mut j = Jobs::new(); j.add(move || { let _x = &v; }); j.all.pop().unwrap() });
    case!("jobs in a chain", v, Jobs::new().with(move || { let _x = &v; }).all.pop().unwrap());
    case!("bound of the struct", v, { let mut b = BoundAll { all: Vec::new() }; b.all.push(move || { let _x = &v; }); b.all.pop().unwrap() });
    case!("assigned element", v, { let mut all = queue(); all.push(move || { let _x = &v; }); all.remove(0) });
    case!("queue in a cell", v, { let all = RefCell::new(queue()); all.borrow_mut().push(move || { let _x = &v; }); all.into_inner().pop().unwrap() });
    case!("unwrap_or", v, none().unwrap_or(move || { let _x = &v; }));
    case!("same in give_one", v, give_one(same(move || { let _x = &v; })));
    case!("array of functions", v, { let g = [give_one, give_one]; g[0](move || { let _x = &v; }) });
    case!("reference to a function", v, { let g = &give_one; g(move || { let _x = &v; }) });
    case!("boxed function", v, { let g = Box::new(give_one); g(move || { let _x = &v; }) });
    case!("constructor in a variable", v, { let g = Bound; g(move || { let _x = &v; }).0 });
    case!("made tuple", v, made_tuple(|| (move || { let _x = &v; }, 1)));
    case!("made some", v, made_some(|| Some(move || { let _x = &v; })));
    case!("made block", v, made(|| { let _n = 1; move || { let _x = &v; } }));
    case!("made if", v, made(|| if true { move || { let _x = &v; } } else { loop {} }));
    case!("made match", v, made(|| match 1 { _ => move || { let _x = &v; } }));
    case!("made free", v, give_one(made_free(|| move || { let _x = &v; })));
    case!("made inside made", v, { let f = made(|| { made_free(|| move || { let _x = &v; }) }); f });
    case!("break in a let", v, { let f = loop { break move || { let _x = &v; }; }; needs(&f); f });
    case!("trait's parameter", v, 1u8.put(move || { let _x = &v; }));
    case!("trait's method", v, 1u8.put_one(move || { let _x = &v; }));
    case!("trait's path", v, OfTrait::put(&1u8, move || { let _x = &v; }));
    case!("result of another", v, made_first(|| move || { let _x = &v; }, None));
    case!("return in made if", v, made(|| { if true { return move || { let _x = &v; }; } loop {} }));
    case!("nested break", v, give_one('a: { loop { break 'a move || { let _x = &v; }; } }));
    case!("bound of the first argument", v, pass(none(), move || { let _x = &v; }));
    case!("break in some", v, give(Some(loop { break move || { let _x = &v; }; })).unwrap());
    case!("made", v, made(|| move || { let _x = &v; }));
    case!("made by a return", v, made(|| { return move || { let _x = &v; }; }));
    case!("no bound on either", v, pass(None, move || { let _x = &v; }));
    case!("bound of a variable", v, { let y = none(); pass(y, move || { let _x = &v; }) });
    case!("assigned", v, { let mut f; if false { f = one(); } f = move || { let _x = &v; }; f });
    print!("told:"); { let f = told(); f(); print!(" called"); } println!();
    print!("told by a return:"); { let f = told_by_return(); f(); print!(" called"); } println!();
    case!("impl argument", v, || give_impl(move || { let _x = &v; }));

    print!("beside a bare let:"); beside_a_bare_let(); println!();
    print!("bound beside a bare let:"); bound_beside_a_bare_let(); println!();
    print!("reference in some:"); { let v = Loud("v"); give_some_reference(Some(&move || { let _x = &v; })).unwrap()(); print!(" called"); } println!();

    print!("called twice:");
    let v = Loud("v");
    let mut f = give(Some(move || { let _x = &v; })).unwrap();
    f();
    print!(" called");
    f();
    print!(" again");
    drop(f);
    println!();
}
