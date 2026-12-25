// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// In Rust, such a closure is `FnOnce` if what it is passed through was made of a function that asks for that, or in a
// few other cases, and else not.

fn give<F: FnOnce()>(f: F) -> F {
    f
}

fn of_a_function(text: String) {
    let pass: &dyn Fn(_) -> _ = &give;
    pass(move || println!("{text}"))();
}

fn of_a_closure(text: String) {
    let pass: Box<dyn Fn(_) -> _> = Box::new(|f| give(f));
    pass(move || println!("{text}"))();
}

fn hide<T>(f: impl Fn(T) -> T) -> impl Fn(T) -> T {
    f
}

fn of_a_hidden_closure(text: String) {
    let pass = hide(|f| give(f));
    pass(move || println!("{text}"))();
}

fn same<F>(f: F) -> F {
    f
}

// Two functions make a pointer in Rust, whose bounds are lost. One function in every branch keeps its own.

fn of_branches(is_asked: bool, text: String) {
    (if is_asked { give } else { same })(move || println!("{text}"))();
}

fn of_equal_branches(is_asked: bool, text: String) {
    (if is_asked { give } else { give })(move || println!("{text}"))();
}

fn of_arms(number: u8, text: String) {
    (match number { 0 => give, _ => same })(move || println!("{text}"))();
}

fn of_a_branch_in_a_variable(is_asked: bool, text: String) {
    let pass = if is_asked { give } else { give };
    pass(move || println!("{text}"))();
}

fn of_a_passed_branch(is_asked: bool, text: String) {
    call(if is_asked { give } else { give }, move || println!("{text}"))();
}

// A pointer's type has lost the bounds, unless what makes the pointer has them too.

fn get<F: FnOnce()>() -> fn(F) -> F {
    give
}

struct Table<F> {
    run: fn(F) -> F,
}

impl<F: FnOnce()> Table<F> {
    fn new() -> Self {
        Table { run: give }
    }
}

fn of_a_pointer(text: String) {
    let pass: fn(_) -> _ = give;
    pass(move || println!("{text}"))();
}

fn of_a_returned_pointer(text: String) {
    get()(move || println!("{text}"))();
}

fn of_a_field(text: String) {
    (Table::new().run)(move || println!("{text}"))();
}

fn of_an_element(text: String) {
    [give, same][0](move || println!("{text}"))();
}

// A closure hands on what it needs only if it needs that of a `&mut`, or of another type with no subtypes.

fn need<F: FnOnce()>(_: &F) {}

fn need_mut<F: FnOnce()>(_: &mut F) {}

fn call<F, G: Fn(F) -> F>(g: G, f: F) -> F {
    g(f)
}

fn of_a_need(text: String) {
    (|f| { need(&f); f })(move || println!("{text}"))();
}

fn of_a_mutable_need(text: String) {
    (|mut f| { need_mut(&mut f); f })(move || println!("{text}"))();
}

fn of_a_closure_that_calls(text: String) {
    let pass = |f| give(f);
    pass(move || println!("{text}"))();
}

fn of_a_passed_closure(text: String) {
    call(|mut f| { need_mut(&mut f); f }, move || println!("{text}"))();
}

fn call_pointer<F>(pass: fn(F) -> F, f: F) -> F {
    pass(f)
}

fn of_a_function_that_becomes_a_pointer(text: String) {
    call_pointer(give, move || println!("{text}"))();
}

// One that is a parameter beside the closure is no clearer.

fn call_dyn<F>(pass: &dyn Fn(F) -> F, f: F) -> F {
    pass(f)
}

fn of_a_dyn_that_is_passed(text: String) {
    call_dyn(&give, move || println!("{text}"))();
}

fn call_box<F>(f: F, pass: Box<dyn FnOnce(F) -> F>) -> F {
    pass(f)
}

fn of_a_box_that_is_passed(text: String) {
    call_box(move || println!("{text}"), Box::new(give))();
}

// These are fine.

fn in_a_variable(text: String) {
    let pass: &dyn Fn(_) -> _ = &give;
    let f = move || println!("{text}");
    pass(f)();
}

fn in_a_variable_for_branches(is_asked: bool, text: String) {
    let f = move || println!("{text}");
    (if is_asked { give } else { same })(f)();
}

fn in_a_variable_for_a_pointer(text: String) {
    let pass: fn(_) -> _ = give;
    let f = move || println!("{text}");
    pass(f)();
}

fn in_a_variable_for_a_closure(text: String) {
    let f = move || println!("{text}");
    (|mut f| { need_mut(&mut f); f })(f)();
}

fn of_a_passed_function(text: String) {
    call(give, move || println!("{text}"))();
}

fn of_a_hidden_function(text: String) {
    let pass = hide(give);
    pass(move || println!("{text}"))();
}

fn with_no_bound_on_a_passed_dyn(text: String) {
    call_dyn(&same, move || println!("{text}"))();
}

fn beside_another_dyn(text: String) {
    fn call<F: FnOnce()>(_: &dyn Fn(u8) -> u8, f: F) {
        f()
    }
    call(&|x| x, move || println!("{text}"));
}

fn with_no_bound(text: String) {
    let pass: &dyn Fn(_) -> _ = &|f| f;
    let f = pass(move || println!("{text}"));
    f();
}

fn with_no_bound_on_a_pointer(text: String) {
    let pass: fn(_) -> _ = same;
    let f = pass(move || println!("{text}"));
    f();
}

fn with_a_known_type(pass: &dyn Fn(Box<dyn FnOnce()>), text: String) {
    pass(Box::new(move || println!("{text}")));
}

fn main() {}
