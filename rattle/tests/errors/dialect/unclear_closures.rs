// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// In Rust, such a closure is `FnOnce` if the callee was made of a function, and not if it was made of a closure.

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

fn of_a_hidden_function(text: String) {
    let pass = hide(give);
    pass(move || println!("{text}"))();
}

// These are fine.

fn in_a_variable(text: String) {
    let pass: &dyn Fn(_) -> _ = &give;
    let f = move || println!("{text}");
    pass(f)();
}

fn with_no_bound(text: String) {
    let pass: &dyn Fn(_) -> _ = &|f| f;
    let f = pass(move || println!("{text}"));
    f();
}

fn with_a_known_type(pass: &dyn Fn(Box<dyn FnOnce()>), text: String) {
    pass(Box::new(move || println!("{text}")));
}

fn main() {}
