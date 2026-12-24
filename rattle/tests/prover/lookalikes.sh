#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Where a name in a contract looks like one of the code's names, it means that one, or it is refused. Each refused
# program stands beside one like it that is fine.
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

{
  printf '%s\n' 'from Prim.Native.Nat use ℕ' 'from RattleOwnership.Formula use Definition, ftrue' \
    'pub from RattleOwnership.Model use Model' 'from std.Option use none' 'abbrev pub nothing {𝓁} : Definition {𝓁}' \
    'nothing = record { owned = λ _ _. ftrue; lent = λ _ _ _. ftrue; pinned = none; }'
  for name in LIMIT side Item Е T lid; do
    printf 'abbrev pub %s : ℕ\n%s = 5\n' "$name" "$name"
  done
} > "$work/Specs.antt"
misses=0

# Runs both steps on a crate's source.
prove() {
  echo "$1" > "$work/app.rt"
  local below=(--interface "$work/core.interface" --contracts "$work/core.contracts")
  proving_step contracts app "${below[@]}" --antt "Lib.antt=$work/Specs.antt" "$work/app.rt" &&
    proving_step theorem app "${below[@]}" --contracts "$work/app.contracts" "$work/app.rt"
}

missed() {
  misses=$((misses + 1))
  printf '%s: %s\n' "$1" "$2"
  head -c 1500 "$work/errors"
}

# Takes words that the errors have, and a crate's source.
refused() {
  if prove "$2" > "$work/errors" 2>&1; then
    missed "accepted instead of \"$1\"" "$2"
  elif ! grep -qF -- "$1" "$work/errors"; then
    missed "refused, but not with \"$1\"" "$2"
  fi
}

accepted() {
  prove "$1" > "$work/errors" 2>&1 || missed "refused" "$1"
}

i='ghost { from Rattle.app.specs use LIMIT, side, Item, T, lid };'

# The names of a function around an item in its body.
refused '`side` is not in scope' "$i pub fn f(side: u8) { fn g() requires { side ≡ 5 } {} }"
refused '`side` is not in scope' "$i pub fn f() { let side = 1u8; fn g() requires { side ≡ 5 } {} }"
refused '`T` is not in scope' "$i pub fn f<T>() { fn g() requires { T ≡ 5 } {} }"
refused '`T` is not in scope' "$i pub fn f<const T: usize>() { fn g() requires { T ≡ 5 } {} }"
refused '`T` is not in scope' "$i pub struct S<T>(T); impl<T> S<T> { fn f() { fn g() requires { T ≡ 5 } {} } }"
refused '`T` is not in scope' "$i pub fn f<level T>() { fn g() requires { T ≡ 5 } {} }"
refused '`side` is not in scope' "$i pub fn f() { let h = |side: u8| { fn g() requires { side ≡ 5 } {} }; }"
refused '`min` is not in scope' 'pub fn f(min: u8) { fn g() requires { min 1 2 ≡ 1 } {} }'
accepted "$i pub fn f(other: u8) { fn g(side: u8) requires { side ≡ 5 } {} fn h() requires { lid ≡ 5 } {} }"

# Letters.
refused "can have only ASCII's characters" 'ghost { from Rattle.app.specs use Е }; pub fn f() requires { Е ≡ 5 } {}'
refused "can have only ASCII's characters" \
  'ghost { from Rattle.app.specs use Е {- x as lid -} }; pub fn f() requires { Е ≡ 5 } {}'
accepted 'ghost { from Rattle.app.specs use {- Е -} lid }; pub fn f() requires { lid ≡ 5 } {}'
accepted 'ghost { from Rattle.app.specs use Е as δ₁ }; pub fn f() requires { δ₁ ≡ 5 } {}'

if ((misses)); then
  echo "$misses programs were not judged as expected"
  exit 1
fi
