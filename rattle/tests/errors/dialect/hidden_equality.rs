// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

#[derive(Clone, Copy, PartialEq, Eq)]
struct Step(Option<fn() -> u8>);

#[derive(PartialEq, Eq)]
struct Plan {
    name: &'static str,
    steps: [&'static Step; 1],
}

// It leads back to itself, and to no function.
#[derive(PartialEq, Eq)]
struct Link(u8, Option<&'static Link>);

fn one() -> u8 {
    1
}

const FIRST: Step = Step(Some(one));
const ALL: Plan = Plan { name: "all", steps: [&FIRST] };
const DIRECT: fn() -> u8 = one;
const LAST: Link = Link(1, None);

fn is_first(step: Step) -> bool {
    matches!(step, FIRST)
}

fn is_all(plan: Plan) -> bool {
    match plan {
        ALL => true,
        _ => false,
    }
}

fn is_one(function: fn() -> u8) -> bool {
    if let DIRECT = function { true } else { false }
}

fn is_last(link: Link) -> bool {
    matches!(link, LAST)
}

// Only a written `==` inside a derived one could change its answer from one test to the next.
struct Odd(u8);

impl PartialEq for Odd {
    fn eq(&self, _: &Self) -> bool {
        false
    }
}

#[derive(PartialEq)]
struct Holder(u8, Odd);

const HELD: Holder = Holder(1, Odd(2));

fn is_held(holder: Holder) -> bool {
    matches!(holder, HELD)
}

fn main() {}
