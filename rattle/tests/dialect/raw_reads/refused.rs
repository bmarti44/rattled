// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: four functions are accepted now, and run in `../replaced_targets`.

fn from_the_receiver(all: &mut &mut Vec<usize>) {
    all.push(unsafe { std::mem::transmute_copy::<_, &mut &mut Vec<usize>>(&all) }.len());
}

fn main() {}
