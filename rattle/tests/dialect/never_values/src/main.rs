// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// A pattern says the type of a value that never comes, as in Rust. If nothing does, that is `!`. Each function prints
// the size of the type that `same` ties to a variable of code that never runs.

#![allow(unused, unreachable_code, unreachable_patterns)]

use std::marker::PhantomData;

struct Held<T> {
    inner: T,
}

fn same<T>(_: PhantomData<T>, _: &T) {}

fn size<T>(_: PhantomData<T>) {
    print!(" {}", size_of::<T>());
}

fn quits() -> ! {
    panic!()
}

fn in_let(leaves: bool) {
    let of = PhantomData;
    if leaves {
        let Held::<u16> { inner } = return;
        same(of, &inner);
    }
    size(of);
}

fn in_let_else(leaves: bool) -> u8 {
    let of = PhantomData;
    if leaves {
        let Some::<u8>(x) = return 1 else { return 2 };
        same(of, &x);
    }
    size(of);
    0
}

fn after_a_panic(leaves: bool) {
    let (of, of_call) = (PhantomData, PhantomData);
    if leaves {
        let Some::<u8>(x) = panic!() else { return };
        same(of, &x);
        let Ok::<u32, u8>(y) = quits() else { return };
        same(of_call, &y);
    }
    size(of);
    size(of_call);
}

fn in_if_let(leaves: bool) -> u8 {
    let of = PhantomData;
    if leaves {
        if let Some::<u32>(x) = return 1 {
            same(of, &x);
        }
    }
    size(of);
    0
}

fn in_while_let() {
    let of = PhantomData;
    let mut rounds = 0;
    'rounds: while rounds < 3 {
        rounds += 1;
        while let Some::<u32>(x) = continue 'rounds {
            same(of, &x);
        }
    }
    size(of);
    print!(" after {rounds}");
}

fn in_match(leaves: bool) -> u8 {
    let (of, of_result) = (PhantomData, PhantomData);
    if leaves {
        let result = match return 1 {
            Some::<u16>(x) if x > 2 => {
                same(of, &x);
                x
            }
            Some(x) => x,
            None => 0,
        };
        same(of_result, &result);
    }
    size(of);
    size(of_result);
    0
}

// A later arm says it.
fn in_later_arms(leaves: bool) -> u8 {
    let (of, of_number) = (PhantomData, PhantomData);
    if leaves {
        match return 1 {
            Some(x) => same(of, &x),
            Some(1u16) | None => {}
        }
        match return 1 {
            1 | 2 => {}
            x => same(of_number, &x),
        }
    }
    size(of);
    size(of_number);
    0
}

// An operand of a comparison, and what `?` gives, in an arm after such a value.
fn compared_in_arms(leaves: bool) -> Option<u8> {
    let (of, of_tried) = (PhantomData, PhantomData);
    if leaves {
        match return Some(1) {
            Some(x) => {
                let is_less = 1u16 < x;
                same(of, &x);
            }
            None => {}
        }
        match return Some(1) {
            Some::<Option<u32>>(x) => {
                let y = x?;
                same(of_tried, &y);
            }
            None => {}
        }
    }
    size(of);
    size(of_tried);
    None
}

fn in_parts(leaves: bool) -> u8 {
    let (of, of_element) = (PhantomData, PhantomData);
    if leaves {
        let (Some::<u8>(x), _) = (return 1, 2) else { return 2 };
        same(of, &x);
        let [Some::<u16>(y), _] = [return 1, None] else { return 2 };
        same(of_element, &y);
    }
    size(of);
    size(of_element);
    0
}

fn from_a_closure(leaves: bool) -> u8 {
    let of = PhantomData;
    if leaves {
        let ends = || panic!();
        let Some::<u32>(x) = ends() else { return 2 };
        same(of, &x);
    }
    size(of);
    0
}

fn from_a_block(leaves: bool) -> u8 {
    let of = PhantomData;
    if leaves {
        match {
            return 1;
        } {
            Some::<u16>(x) => same(of, &x),
            None => {}
        }
    }
    size(of);
    0
}

// Later code says it.
fn by_later_code(leaves: bool) -> u8 {
    let (of, of_payload, of_branch) = (PhantomData, PhantomData, PhantomData);
    if leaves {
        let x = return 1;
        let y: u32 = x;
        same(of, &x);
        let Some(z) = return 1 else { return 2 };
        let list: Vec<u16> = vec![z];
        same(of_payload, &z);
        let either = if leaves {
            let never = return 1;
            never
        } else {
            5u8
        };
        same(of_branch, &either);
    }
    size(of);
    size(of_payload);
    size(of_branch);
    0
}

// So it is with a variable of the type `!` itself.
fn of_a_variable(pair: Option<(!, u8)>) {
    let (of, of_match) = (PhantomData, PhantomData);
    if let Some((never, _)) = pair {
        let x = never;
        let y: u32 = x;
        same(of, &x);
        match never {
            Some::<u8>(z) => same(of_match, &z),
            None => {}
        }
    }
    size(of);
    size(of_match);
}

fn said_by_nothing(leaves: bool) -> u8 {
    let (of, of_match, of_ref) = (PhantomData, PhantomData, PhantomData);
    if leaves {
        let x = return 1;
        same(of, &Some(x));
        match return 1 {
            x => same(of_match, &Some(x)),
        }
        let ref x = return 1;
        same(of_ref, x);
    }
    size(of);
    size(of_match);
    size(of_ref);
    0
}

// One alternative that reads it is enough.
fn in_alternatives(leaves: bool) -> u8 {
    if leaves {
        match return 1 {
            1 | _ => {}
        }
        match todo!() {
            _ | Some(2u8) => {}
        }
        let (_ | (3 | _)) = return 2;
    }
    0
}

fn is_true() -> bool {
    true
}

// Naming a place reads nothing, so there each arm has to read the value, and else the type is `!`. A block moves the
// value out of its place.
fn in_a_place(result: Result<u8, !>) {
    let (of_guard, of_choice, of_field) = (PhantomData, PhantomData, PhantomData);
    let (of_reads, of_block) = (PhantomData, PhantomData);
    if let Err(never) = result {
        match never {
            _ if is_true() => {}
            x => {
                let y: u16 = x;
                same(of_guard, &x);
            }
        }
        match never {
            x => {
                let y: u16 = x;
                same(of_choice, &x);
            }
            #[allow(unreachable_patterns)]
            _ | _ => {}
        }
        let pair = (never, 1u8);
        match (pair.0) {
            _ if is_true() => {}
            x => {
                let y: u16 = x;
                same(of_field, &x);
            }
        }
        match never {
            _x if is_true() => {}
            2 => {}
            x @ _ => {
                let y: u16 = x;
                same(of_reads, &x);
            }
        }
        match { never } {
            _ if is_true() => {}
            x => {
                let y: u16 = x;
                same(of_block, &x);
            }
        }
    }
    size(of_guard);
    size(of_choice);
    size(of_field);
    size(of_reads);
    size(of_block);
}

fn main() {
    in_let(true);
    in_let(false);
    println!(" let");
    println!(" let else {}", in_let_else(true) + in_let_else(false));
    after_a_panic(false);
    println!(" panic");
    println!(" if let {}", in_if_let(true) + in_if_let(false));
    in_while_let();
    println!(" while let");
    println!(" match {}", in_match(true) + in_match(false));
    println!(" later arms {}", in_later_arms(true) + in_later_arms(false));
    println!(" compared {:?} {:?}", compared_in_arms(true), compared_in_arms(false));
    println!(" parts {}", in_parts(true) + in_parts(false));
    println!(" closure {}", from_a_closure(false));
    println!(" block {}", from_a_block(true) + from_a_block(false));
    println!(" later code {}", by_later_code(true) + by_later_code(false));
    of_a_variable(None);
    println!(" variable");
    println!(" nothing {}", said_by_nothing(true) + said_by_nothing(false));
    println!(" alternatives {}", in_alternatives(true) + in_alternatives(false));
    in_a_place(Ok(1));
    println!(" place");
}
