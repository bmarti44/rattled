// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// Where a statement or an arm starts with `& ..{}`, Rust ends the range at the block, and nowhere else.
// So a range needs brackets after any prefix.

struct Mark;

fn starts_a_statement() {
    & ..{} | Mark;
}

fn holds_a_range() {
    & .. ..{} | Mark;
}

fn starts_an_arm(it: u8) {
    match it {
        _ => &mut ..=if true {} | Mark,
    }
}

fn stands_elsewhere() {
    let range = -..unsafe {};
}

fn ends_at_no_block() {
    let range = &..3;
}
