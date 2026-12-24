#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# `--explain` shows what each clause means, whatever it looks like. The expected text is written by hand.
source "$(dirname "$0")/steps.sh"
library=app

cat > "$work/specs.antt" << 'END'
from Prim.Native.Nat use ℕ, ◌≤◌
from std.Path use ◌≡◌

-- It reads as if `a` came first.
infix 50 ◌≼◌
pub ◌≼◌ : ℕ → ℕ → Type 0
a ≼ b = b ≤ a

pub AreAlike : {A : Type 0} → A → A → Type 0
AreAlike a b = a ≡ b
END

cat > "$work/app.rt" << 'END'
#[lang = "prelude"] pub mod prelude {}
ghost { from Rattle.app.specs use ◌≼◌ };

const MOST: u8 = 9;

pub trait Priced {
    ghost price: { Self → ℕ };
    fn cost(&self) -> u8 ensures { result ≡ price self.now };
}

pub struct Shelf { used: u8, ghost fits: { used ≤ 9 } }

fn count(from: &u8, limit: u8) -> u8
    requires alike { specs.AreAlike from.now limit }
    requires { limit ≤ types.MOST }
    ensures small { result ≼ limit }
    ensures {
        result ≤ limit -- 1
    }
    total_if { limit ≡ 3 }
    panics_only_if { limit ≡ 7 }
{ 0 }

fn counted() {}

fn idle() spec { λ run. limited_to (λ _. no_effects) this-clauses run } {}

fn least(x: u8)
    ghost bound: { ℕ }
    requires { bound < x }
{}

pub fn same(x: u8) -> u8
    spec { λ run. total (λ _ _. no_effects) (λ _ _. ⊤) run (λ _ x result. result ≡ x) }
{ 0 }

pub trait Weighed {
    ghost weight: { Self → ℕ };
    ghost law: { (it : Self) → weight it ≡ weight it } = { λ _. refl };
}

fn main() {}
END

given=("$work/app.rt" "${logic[@]}" --checked-logic "$work/app.logic" --untracked)
specs=(--spec "Lib.antt=$work/specs.antt")

# explained PREFIX...
explained() {
  step theorem app "${given[@]}" "${specs[@]}" --trial --explain $(printf -- '--only %s ' "$@")
  sed "s|^$work/||" "$work/app.theorem"
}

# refused MESSAGE ARGUMENT...
refused() {
  fails step theorem app "${given[@]}" "${@:2}" && grep -qF -- "$1" "$work/errors" || { cat "$work/errors"; exit 1; }
}

step logic app "${logic[@]}"

# They are in the order of the source. No body here meets its contract, and that doesn't matter.
explained least count- Shelf Priced-cost > "$work/found"
diff - "$work/found" << 'END'
app.rt:8
"Rattle.app.contracts.Priced-cost-ensures-as-written" = λ this_target Self Self-Priced these-ghosts this-call self result. let price : Self → "Prim.Native.Nat.ℕ" = Self-Priced.price in "std.Path.◌≡◌" {0} "Prim.Native.Nat.ℕ" result (price self.now)

app.rt:11
"Rattle.app.contracts.Shelf-invariant-as-written" = λ this_target this-value. let used : "Prim.Native.Nat.ℕ" = this-value.used in {fits : "Prim.Native.Nat.◌≤◌" used (\nat 9)}

app.rt:14
"Rattle.app.crate.contracts.count-requires-alike.@abbrev" = λ these-ghosts this-call from limit. "Rattle.app.specs.AreAlike" "Prim.Native.Nat.ℕ" from.now limit

app.rt:15
"Rattle.app.crate.contracts.count-requires-unnamed-2.@abbrev" = λ these-ghosts this-call from limit. "Prim.Native.Nat.◌≤◌" limit "Rattle.app.types.MOST"

app.rt:16
"Rattle.app.crate.contracts.count-ensures-small.@abbrev" = λ these-ghosts this-call from limit result. "Rattle.app.specs.◌≼◌" result limit

app.rt:17
"Rattle.app.crate.contracts.count-ensures-unnamed-2.@abbrev" = λ these-ghosts this-call from limit result. "Prim.Native.Nat.◌≤◌" result limit

app.rt:20
"Rattle.app.crate.contracts.count-total_if-as-written.@abbrev" = λ this-call from limit. "std.Path.◌≡◌" {0} "Prim.Native.Nat.ℕ" limit (\nat 3)

app.rt:21
"Rattle.app.crate.contracts.count-panics_only_if-as-written.@abbrev" = λ this-call from limit. "std.Path.◌≡◌" {0} "Prim.Native.Nat.ℕ" limit (\nat 7)

app.rt:29
"Rattle.app.crate.contracts.least-Ghosts-as-written.@abbrev" = {bound : "Prim.Native.Nat.ℕ"}

app.rt:30
"Rattle.app.crate.contracts.least-requires-as-written" = λ this_target these-ghosts this-call x. let bound : "Prim.Native.Nat.ℕ" = these-ghosts.lower.bound in "Prim.Native.Nat.◌<◌" bound x

END

# spec PREFIX NAME TEXT: that clause is all there is, and it has this text among the generator's own.
spec() {
  explained "$1" > "$work/found"
  [ "$(grep -o '^"[^"]*"' "$work/found")" = "\"Rattle.app.$2\"" ] && grep -qF -- "$3" "$work/found" ||
    { cat "$work/found"; exit 1; }
}
spec same contracts.same-triple-0-as-written \
  'in total (λ this-call x. "RattleDescriptions.Mode.no_effects" {𝓁}) (λ this-call x. "RattleGenerated.Prelude.⊤") run (λ this-call x result. "std.Path.◌≡◌" {0} "Prim.Native.Nat.ℕ" result x)'
spec idle crate.contracts.idle-allows-as-written.@abbrev \
  'limited_to (λ this-call. "RattleDescriptions.Mode.no_effects" {𝓁}) this-clauses run)'

# A trait's law is in the type, and its proof in the body. No other type is worth a line.
explained Weighed > "$work/found"
diff - <(cut -d ' ' -f 1 "$work/found") << 'END'
app.rt:38
"Rattle.app.contracts.Weighed-weight-as-type"

app.rt:39
"Rattle.app.contracts.Weighed-default-law"
"Rattle.app.contracts.Weighed-default-law"

END
grep -qF '(it : Self) → "std.Path.◌≡◌" {0} "Prim.Native.Nat.ℕ" (weight it) (weight it)' "$work/found" &&
  grep -q '^"Rattle.app.contracts.Weighed-default-law" = .*"std.Path.refl"' "$work/found" ||
  { cat "$work/found"; exit 1; }

refused 'no clause is named `counted`' "${specs[@]}" --trial --explain --only counted
refused '`--explain` needs `--trial` and `--only`' --trial --explain
refused '`--explain` needs `--trial` and `--only`' --explain --only count

step contracts app "${given[@]}" --antt "Lib.antt=$work/specs.antt"
refused '`--explain` takes the specs' --contracts "$work/app.contracts" --trial --explain --only count

# Each clause is there by its own name, which may be that of what a trait or a type declares. With specs/Impls.antt,
# those declarations move away.
cat > "$work/app.rt" << 'END'
#[lang = "prelude"] pub mod prelude {}
pub trait Drawn { fn draw(&self) ensures Value { ⊤ } ensures Members { ⊤ }; }
unsafe extern "C" { pub safe fn given() -> u8 ensures Value { result ≤ 3 }; }
fn hidden(x: u8) requires Value { x ≤ 3 } requires other { x ≤ 200 } ensures Members { ⊥ } {}
pub fn shown(x: u8) requires Value { x ≤ usize_bits } ensures Members { ⊥ } {}
fn logged(x: u8) requires first { x ≤ 3 } requires { x ≤ 4 } requires io { ⊤ } always io { ⊤ } {}
fn main() -> u8 ensures Value { result ≡ 3 } { 3 }
END
echo 'from std.Bool use Bool' > "$work/impls.antt"
for more in '' "Impls.antt=$work/impls.antt"; do
  specs+=(${more:+--spec "$more"})
  explained Drawn given hidden shown logged main | sed -n 's/\.@abbrev"/"/; s/^"[^"]*\.\([^".]*\)" = .*/\1/p' > "$work/found"
  diff - "$work/found" << 'END'
Drawn-draw-ensures-Value
Drawn-draw-ensures-Members
given-ensures-Value
hidden-requires-Value
hidden-requires-other
hidden-ensures-Members
shown-requires-Value
shown-ensures-Members
logged-requires-first
logged-requires-unnamed-2
logged-io-requires-as-written
logged-io-always-as-written
main-ensures-Value
END
done
