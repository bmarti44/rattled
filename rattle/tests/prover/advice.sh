#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: tests of the default tactic, which a crate has without asking, and of
# the advice about a false goal and about a function that may panic. The logic comes as the build checked it.
# The counterexamples below also distinguish the order of the two default tactics with and without a request.

# Checks that an error advises only what applies, and that following its advice works.
source "$(dirname "$0")/steps.sh"
library=core
if [[ ${RATTLED_ORDER_IDENTITY:-} == 1 ]]; then
  compiler_sum=$(sha256sum < "$RATTLE")
  echo "return-order-v1 advice ${compiler_sum%% *}"
fi

proving_step() {
  step "$@" "${logic[@]}" --checked-logic "$CHECKED_LOGIC"
}

# Keep one test of tracking the contracts of a crate as large as core. The build uses --untracked.
core=$(dirname "$0")/../../library/core
step interface core "$core/src/lib.rt"
proving_step contracts core "$core/src/lib.rt" $(find -L "$core/specs" -name '*.antt' -printf '--antt %P=%p\n') \
  $(find -L "$core/proofs" -path '*/proofs/Impls*.antt' -printf '--antt ../proofs/%P=%p\n')

# Takes a crate's source.
proofs=()
proved() {
  echo "$1" > "$work/app.rt"
  proving_step theorem app --interface "$work/core.interface" --contracts "$work/core.contracts" "${proofs[@]}" "$work/app.rt"
}

unexpected() {
  echo "expected $1"
  cat "$work/errors"
  exit 1
}

# Takes a crate's source, and then words that its errors have.
told() {
  fails proved "$1" || unexpected "a refusal of: $1"
  for words in "${@:2}"; do
    grep -qF -- "$words" "$work/errors" || unexpected "an error with: $words"
  done
}

but_not() {
  for words; do
    ! grep -qF -- "$words" "$work/errors" || unexpected "no error with: $words"
  done
}

# ---- A goal that needs a mark

cell='#[derive(Clone, Copy, PartialEq)] enum Cell { Wall, Open }
  #[never_panics] fn is_wall(it: Cell) -> bool { it == Cell::Wall }
  #[total] fn are_same(a: Option<Cell>, b: Option<Cell>) -> bool { a == b }'
told "$cell" 'the derived `Cell::eq` lets it panic' 'goal eq-allowed is false' "only what its bounds' methods do" \
  'mark `Cell` `#[total]`, or start the crate with `#![total(derives)]`' 'remove its `#[never_panics]`'
but_not 'answer each'
proved "#[total] $cell"
proved "#![total(derives)] $cell"

# The clause is true, but no tactic here knows much of squares.
told '#![total] #[partial] fn g() {} fn f(a: u8) ensures { a * a % 4 ≤ 1 } { g(); }' 'lets it run forever or panic' \
  'remove `#[partial]` from `g`' 'mark it `#[partial]`' 'answer each other goal' 'pub f-returns'
proved '#![total] #[partial] fn g() {} #[partial] fn f() { g() }'

told '#![total] #[derive(Clone, Copy, PartialEq)] #[partial] struct A(u8); #[derive(Clone, Copy, PartialEq)] struct B(A);' \
  'remove `#[partial]` from `A`'
but_not 'to let `eq`'

# If the function can't be marked, a `try_` function beside it may do.
twins='macro_rules! twins { () => { #[partial] fn go() { panic!() } #[partial] #[never_panics] fn try_go() {} } } twins!();'
told "$twins #[partial] #[never_panics] fn f() { go(); }" 'the contract of `go` lets it panic' 'call `try_go` instead, which never panics'
told "$twins #[total] fn f() { go(); }" 'the contract of `go` lets it run forever or panic'
but_not 'call `try_go`'
# `try_lock` doesn't wait, so it does something else.
told "${twins//go/lock} #[partial] #[never_panics] fn f() { lock(); }" 'the contract of `lock` lets it panic'
but_not 'call `try_lock`'

# The advice about a module of specs/ is about this crate's own, and `core` has none of that name.
printf 'from Prim.Native.Nat use ℕ\nabbrev pub twice : ℕ → ℕ\ntwice a = a\n' > "$work/Half.antt"
printf 'pub mod Half\nfrom Rattle.core.specs use Half\n' > "$work/Specs.antt"
proofs=(--spec "Lib.antt=$work/Specs.antt" --spec "Half.antt=$work/Half.antt")
told 'fn f() {}' 'module `Rattle.core.specs` has no `Half`'
but_not 'is a module there'
proofs=()

# A derived drop needs no mark of its own.
told 'struct A; impl Drop for A { fn drop(&mut self) {} } #[derive(Drop)] struct B(A); #[total] fn f(it: B) {}' 'the derived `B::drop`'
but_not 'mark `B`'

# A clause of the caller's or the callee's may make the goal true.
told 'fn g() {} fn some(a: u8) total_if { a ≡ 1 } panics_only_if { a ≡ 1 } { if a == 1 { g() } }
  #[total] fn f(a: Option<u8>) { some(1); a.unwrap(); }' 'goal g-ends' 'goal some-allowed' 'goal unwrap-allowed' 'if a goal is false'
but_not 'lets it' 'to let'

# ---- A false goal

told 'fn f(a: u8) -> u8 { a + 1 }' '-- the goal is false for a = 255' 'if a goal is false, fix the code or its contract' \
  "for values that can't occur, say so in an invariant or in a callee's \`ensures\`"
but_not 'answer each' 'known = grind_qf' 'bring in a hypothesis'

# The answer to paste is for a goal that may be true, though it isn't the first.
told 'fn f(a: u8) -> u8 ensures { a * a % 4 ≤ 1 } { a + 1 }' 'the goal is false for a = 255' 'otherwise answer each other goal' 'pub f-returns'
but_not 'pub f-overflow'

# ---- The default tactic

# Both tactics find the same counterexamples. The one tried first explains the failure.
# A call named returns can take the first step name, or even make a goal that looks
# like a postcondition. Test those alongside actual return clauses in the same run.
marker='abbrev pub grind_first_on_direct_returns? : Unit {0}
grind_first_on_direct_returns? = tt'
proofs=(--antt "Lib.antt=$work/Lib.antt")
printf '%s\n' "$marker" > "$work/Lib.antt"
told 'fn plain(a: u8) -> u8 ensures { result ≡ 0 } { a }
fn branching(a: u8) -> u8 ensures within { result ≡ 7 } { if a == 0 { return 1; } a }
fn two(a: u8) -> u8 ensures same { result ≡ a } ensures { result ≡ 1 } { a }
fn returns() {}
fn counted(a: u8) -> u8 ensures { result ≡ 0 } { returns(); a }
fn counted_named(a: u8) -> u8 ensures bound { result ≡ 0 } { returns(); a }
mod collision {
  #[partial] fn returns(a: u8) -> u8 { a }
  #[never_panics] fn f(a: u8) -> u8 ensures allowed { result ≡ 0 } { let clause = returns(a); clause }
}' 'found 6 errors' '-- the goal is false for a = 1' 'if a goal is false, fix the code or its contract'
but_not 'answer each'
first_tactic() {
  awk -v goal="$1," -v tactic="\`$2\`:" '
    $1 == "goal" { wanted = ($2 == goal) }
    wanted && /the goal does not follow/ { if ($2 == tactic) found++; wanted = 0 }
    END { exit (found != 1) }
  ' "$work/errors" || unexpected "$2 on $1"
}
first_tactic returns grind
first_tactic returns-clause-within grind
first_tactic returns-then-a-eq0-clause-within grind_qf
first_tactic returns-clause-unnamed-2 grind_qf
first_tactic returns-2 grind_qf
first_tactic returns-2-clause-bound grind_qf
first_tactic returns-clause-allowed grind_qf
first_tactic returns-clause-allowed-2 grind_qf

plain='fn plain(a: u8) -> u8 ensures { result ≡ 0 } { a }'
proofs=()
told "$plain" 'found 1 error'
first_tactic returns grind_qf

# The exact public declaration is required. The ordinary checker still checks its body.
proofs=(--antt "Lib.antt=$work/Lib.antt")
printf '%s\n' "$marker" | sed 's/abbrev pub/abbrev/' > "$work/Lib.antt"
told "$plain" 'found 1 error'
first_tactic returns grind_qf
printf '%s\n' "$marker" | sed 's/= tt/= missing_marker_value/' > "$work/Lib.antt"
told 'fn f() {}' '`missing_marker_value` is not in scope' 'Lib.antt:2:34' 'found 1 error'

# A child declares the marker. The root aliases a ruleset under the same name.
proofs=(--antt "Lib.antt=$work/Lib.antt" --antt "Child.antt=$work/Child.antt")
printf '%s\n' "$marker" > "$work/Child.antt"
printf '%s\n' 'pub mod Child' 'pub from native.List use lengths as grind_first_on_direct_returns?' > "$work/Lib.antt"
told "$plain" 'found 1 error'
first_tactic returns grind_qf
# The same child cannot hide a real request in the root.
printf '%s\n' 'pub mod Child' "$marker" > "$work/Lib.antt"
told "$plain" 'found 1 error'
first_tactic returns grind
proofs=()

# A crate with no proofs/ has `auto`, which knows what `&` does, as `grind_qf` alone doesn't.
masked='fn f(a: u8, b: u8) -> u8 ensures { result ≤ a } { a & b }'
proved "$masked"
named='fn f(a: u8, b: u8) -> u8 ensures within { result ≤ a } { a & b }'
proved "$named"

# The universal hypothesis has no function call for auto to match. The fallback
# instantiates it at j. Check the generated answer and the first tactic on its own.
bound='fn f(a: u8) -> u8 ensures { ((i : ℕ) → a ≤ i) → (j : ℕ) → result ≤ j + 1 } { a }'
proved "$bound"
proofs=(--antt "Lib.antt=$work/Lib.antt")
printf '%s\n' "$marker" > "$work/Lib.antt"
proved "$bound"
cat > "$work/Lib.antt" <<'END'
from RattleGenerated.Prelude use ThisTarget
mod proofs ⦃this_target : ThisTarget⦄ where
from Rattle.app.crate.needs use f-returns-goal
from Rattle.core.specs.Lemmas.Auto use auto
pub f-returns {𝓁} : f-returns-goal {𝓁}
f-returns known = grind auto
END
told "$bound" '`grind` found no proof' 'found 1 error'

# A crate that names a set has that one and not `auto`, but only for the functions that the name covers.
echo 'pub from native.List use lengths as default_tactic' > "$work/Lib.antt"
told "$masked" '`f` has goals that its tactic' 'goal returns' 'found 1 error'
told "$named" 'goal returns-clause-within' 'pub f-returns-clause-within' 'found 1 error'
lengths='pub from native.List use lengths as m-default_tactic'
printf '%s\n' "$lengths" "$marker" > "$work/Lib.antt"
told "$masked mod m { $masked }" '`m-f` has goals that its tactic' 'found 1 error'
printf '%s\n' "$lengths" 'pub from Rattle.core.specs.Lemmas.Auto use auto as m-f-default_tactic' "$marker" > "$work/Lib.antt"
proved "$masked mod m { $masked }"
echo 'pub from Rattle.core.specs.Lemmas.Auto use auto as default_tactic' > "$work/Lib.antt"
proved "$masked"
proofs=()

# So has a crate whose proofs/ names the hidden law of a type of its own, which each call may use then. `Holder` has a
# model and a private field, so its reader is hidden, and this crate has a part of its own to supply.
printf '%s\n' 'pub from RattleOwnership.Formula use ftrue' 'from Prim.Native.Nat use ℕ' 'unfoldable pub n : ℕ' 'n = 3' > "$work/Specs.antt"
holder='pub struct Token<T>(T); pub struct Holder<T>(Token<T>);
  unsafe impl<T> core::marker::Owns for Token<T> { ghost Value = { ℕ }; ghost decode = { λ _ _. 0 }; ghost agrees = { true };
    ghost definition = { record { owned = λ _ _. specs.ftrue; lent = λ _ _ _. specs.ftrue; pinned = None } }; }
  impl<T> core::marker::Model for Holder<T> { ghost Value = { ℕ }; ghost Holder = { λ token. token }; }
  pub fn keep<T>(it: Holder<T>) -> Holder<T> { it }'
echo "$holder" > "$work/app.rt"
proving_step contracts app --interface "$work/core.interface" --contracts "$work/core.contracts" --antt "Lib.antt=$work/Specs.antt" \
  "$work/app.rt"
for hidden in Token-agrees-Hidden Holder-read-Hidden; do
  grep -q "$hidden" "$work/app.contracts" || { echo "no $hidden"; exit 1; }
done
law='from RattleGenerated.Prelude use ThisTarget
mod proofs {𝓁} ⦃this_target : ThisTarget⦄ where
use Rattle.app.crate.goals {𝓁} as goals
from Rattle.app.contracts {𝓁} use Token-agrees-Hidden
from Rattle.app.specs use n
from Rattle.core.specs.Lemmas.Auto use auto
from std.Path use refl, ◌≡◌
pub Token-agrees-by_hand : goals.Token-agrees
Token-agrees-by_hand = grind
pub by_its_law : ⦃law : Token-agrees-Hidden⦄ → n ≡ 3
unfolding n
by_its_law = refl'
echo "$law" > "$work/Lib.antt"
proofs=(--spec "Lib.antt=$work/Specs.antt" --antt "Lib.antt=$work/Lib.antt")
proved "$holder $masked"
printf '%s\n' "$law" "$marker" 'pub ruleset default_tactic = (auto, by_its_law)' > "$work/Lib.antt"
proved "$holder $masked fn three() -> u8 ensures { result ≡ specs.n } { 3 }"
proofs=()

told 'fn f(a: u8) -> u8 { a + 1 } #[total] fn g(a: &u8) { while *a > 9 {} }' "its tactic doesn't prove" "proofs/ doesn't answer"
but_not 'default_tactic'

# ---- A refused function's goals aren't also reported as missing

printf '%s\n' 'from RattleGenerated.Prelude use ThisTarget' 'mod invariants ⦃this_target : ThisTarget⦄ where' \
  'from Rattle.app.crate.given use f-given' > "$work/Invariants.antt"
proofs=(--antt "Invariants.antt=$work/Invariants.antt")
told '#[unconfined] fn io() {} fn f() { io() }' 'mark the function `#[unconfined]`' 'found 1 error'
told '#[unconfined] fn io() {} fn g() { io() }' 'mark the function `#[unconfined]`' 'has no `f-given`'

# ---- A recursion's size can be pasted

proofs=()
down='#[total] fn f<level m, T>(it: &T, n: u8) { if n > 0 { f(it, n - 1) } }'
told "$down" 'needs a size'
sed -n '/define it in.*like this:/,/ = /s/^      //p' "$work/errors" | sed 's/= \.\./= n/' > "$work/Invariants.antt"
proofs+=(--antt "Invariants.antt=$work/Invariants.antt")
proved "$down"
