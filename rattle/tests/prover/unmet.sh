#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# A function whose `requires` contradicts itself is refused, since every proof about it would pass.
source "$(dirname "$0")/steps.sh"
library=core

proving_step() {
  step "$@" "${logic[@]}" --checked-logic "$work/core.logic"
}

core=$(dirname "$0")/../../library/core
step logic core "${logic[@]}"
step interface core "$core/src/lib.rt"
proving_step contracts core "$core/src/lib.rt" $(find -L "$core/specs" -name '*.antt' -printf '--antt %P=%p\n') \
  $(find -L "$core/proofs" -path '*/proofs/Impls*.antt' -printf '--antt ../proofs/%P=%p\n')

cat > "$work/specs.antt" << 'END'
from Prim.Native.Nat use ℕ, ◌<◌

abbrev pub IsBelow : ℕ → ℕ → Type 0
IsBelow a b = a < b
END
source=(--interface "$work/core.interface" --contracts "$work/core.contracts" "$work/app.rt")

# prove_app ARGUMENT...
prove_app() {
  proving_step contracts app "${source[@]}" --antt "Lib.antt=$work/specs.antt"
  "$@" proving_step theorem app "${source[@]}" --contracts "$work/app.contracts"
}

cat > "$work/app.rt" << 'END'
const MOST: u8 = 9;

fn one_clause(x: u8) requires { x ≡ 0 × 1 ≤ x } {}

pub fn two_clauses(x: u8, y: u8)
    requires low { x < y }
    ensures { x ≡ y }
    requires { y < x }
{}

fn two_cases(x: u8) requires { (x ≡ 0 ⊎ x ≡ 1) × 2 ≤ x } {}

fn by_names(x: u8) requires { specs.IsBelow types.MOST x × x ≤ 3 } {}

pub fn generic<T>(it: T, n: u8) -> T requires { n < n } { it }

async fn later(n: u8) requires { n ≤ 2 } requires { 3 ≤ n } {}

pub trait Shelf {
    fn put(&self, n: u8) requires { n < 0 };
}

impl Shelf for u8 {
    fn put(&self, n: u8) {}
}
END
prove_app fails

while read -r clauses; do
  if ! grep -qF -- "no input meets $clauses, so nobody can call this" "$work/errors"; then
    echo "expected an error about $clauses"
    cat "$work/errors"
    exit 1
  fi
done << 'END'
`requires { x ≡ 0 × 1 ≤ x }`
`requires low { x < y }` together with `requires { y < x }`
`requires { (x ≡ 0 ⊎ x ≡ 1) × 2 ≤ x }`
`requires { specs.IsBelow types.MOST x × x ≤ 3 }`
`requires { n < n }`
`requires { n ≤ 2 }` together with `requires { 3 ≤ n }`
`requires { n < 0 }`
END
# Each is told once, and the impl's method isn't told what its trait's was.
[ "$(grep -c 'no input meets' "$work/errors")" = 7 ] || { cat "$work/errors"; exit 1; }

# A clause that is just `⊥` says so openly. If nobody has a value of a parameter's type, that isn't the clause's doing.
# Whoever calls a closure shows its clause. The last three have contradictions that aren't found.
cat > "$work/app.rt" << 'END'
enum Void {}

pub fn never(x: u8) requires { ⊥ } {}

pub fn never_here(x: u8) requires small { x ≤ 3 } requires never { ⊥ } {}

fn of_none(it: Void, n: u8) requires { n ≤ 3 } { match it {} }

fn of_none_alone(it: Void) requires { it ≡ it } { match it {} }

pub fn of_never(it: !, n: u8) requires { n ≤ 3 } { it }

fn at_one_value(x: u8, y: u8) requires { x ≡ 0 } requires { x ≤ y } requires { y < 1 } {}

fn uncalled() {
    let never = |n: u8| requires { n < n } {};
}

fn beyond(x: u8) requires { 300 ≤ x } {}

fn needs_a_lemma(x: u8, y: u8) requires { x * x + y * y < 2 * (x * y) } {}

pub trait Shelf {
    ghost Fits: { ℕ → Type 0 };
    fn put(&self, n: u8) requires { Fits n };
}

impl Shelf for u8 {
    ghost Fits = { λ _. ⊥ };
    fn put(&self, n: u8) {}
}
END
prove_app
