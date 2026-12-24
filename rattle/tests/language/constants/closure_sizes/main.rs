// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! In generic code, a closure, an `async` block and a function's name each have a type that depends on the
//! parameters there. Only a variable that is never assigned may name one, and it still takes space.

fn has_future<T: 'static>(is_on: bool) -> bool {
    let future = Some(async {
        let _unassigned: T;
        std::future::ready(()).await;
    });
    let chosen = if is_on { &future } else { &None };
    chosen.is_some()
}

fn space<F>(_value: F) -> usize {
    size_of::<F>()
}

/// The table points to `space` at the type of this function's own block.
fn through_a_table<T: 'static>() -> usize {
    let table: &[fn(_) -> usize; 1] = &[space];
    table[0](async {
        let _unassigned: T;
        std::future::ready(()).await;
    })
}

fn seven() -> usize {
    7
}

/// A pointer to a function isn't a closure.
fn through_a_lasting_table<T: 'static>() -> usize {
    let table: &'static [fn() -> usize] = &[seven];
    table[0]() + const { [seven as fn() -> usize] }[0]()
}

fn main() {
    println!("{} {}", has_future::<[u64; 50]>(false), has_future::<[u64; 50]>(true));
    println!("{}", through_a_table::<[u64; 9]>() - through_a_table::<u64>());
    println!("{}", through_a_lasting_table::<u16>());
}
