#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Where a name in a contract looks like one of the code's names, it means that one, or it is refused. Each refused
# program stands beside one like it that is fine. At the end are contracts that would say less than they seem to.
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
  printf '%s\n' 'from Prim.Native.Nat use ℕ' 'from RattleOwnership.Formula use Definition, Formula, fown, ftrue' \
    'from RattleLanguage.Value use Value' 'from RattleOwnership.Name use Name' \
    'pub from RattleOwnership.Model use Model' 'from std.Option use none' 'pub mod Numbers' \
    'abbrev pub nothing {𝓁} : Definition {𝓁}' \
    'nothing = record { owned = λ _ _. ftrue; lent = λ _ _ _. ftrue; pinned = none; }' \
    'abbrev pub Decided {𝓁} : Type 𝓁 → Type 𝓁' 'Decided = Dec' \
    'abbrev pub owned_as {𝓁} : ⦃name : Name {𝓁}⦄ → Model → Value → Formula {𝓁}' \
    'owned_as ⦃name⦄ model value = fown name model value'
  for name in LIMIT side Item Е T lid partial total; do
    printf 'abbrev pub %s : ℕ\n%s = 5\n' "$name" "$name"
  done
} > "$work/Specs.antt"
printf '%s\n' 'from Prim.Native.Nat use ℕ' 'abbrev pub five : ℕ' 'five = 5' > "$work/Numbers.antt"
misses=0

below=(--interface "$work/core.interface" --contracts "$work/core.contracts")

state() {
  echo "$1" > "$work/app.rt"
  proving_step contracts app "${below[@]}" --antt "Lib.antt=$work/Specs.antt" --antt "Numbers.antt=$work/Numbers.antt" \
    "$work/app.rt"
}

# Runs both steps on a crate's source.
prove() {
  state "$1" &&
    proving_step theorem app "${below[@]}" --contracts "$work/app.contracts" "$work/app.rt"
}

# Runs the theorem step alone, as for a program.
prove_program() {
  echo "$1" > "$work/app.rt"
  proving_step theorem app "${below[@]}" --spec "Lib.antt=$work/Specs.antt" --spec "Numbers.antt=$work/Numbers.antt" \
    "$work/app.rt"
}

missed() {
  misses=$((misses + 1))
  printf '%s: %s\n' "$1" "$2"
  head -c 1500 "$work/errors"
}

# Takes words that the errors have, a crate's source, and what runs it.
refused() {
  if "${3:-prove}" "$2" > "$work/errors" 2>&1; then
    missed "accepted instead of \"$1\"" "$2"
  elif ! grep -qF -- "$1" "$work/errors"; then
    missed "refused, but not with \"$1\"" "$2"
  fi
}

accepted() {
  prove "$1" > "$work/errors" 2>&1 || missed "refused" "$1"
}

# For one with an `ensures`, since no proofs come with it.
stated() {
  state "$1" > "$work/errors" 2>&1 || missed "refused" "$1"
}

i='ghost { from Rattle.app.specs use LIMIT, side, Item, T, lid };'

# A name that is made from a trait's.
two='mod a { pub trait Shape { ghost side: { Self → ℕ }; } pub trait Round { ghost side: { Self → ℕ }; } }'
refused 'the code here calls `app::a::Round` `Shape`' \
  "$two use a::Round as Shape; pub fn f<T: a::Shape>(x: &T) requires { T-Shape.side x.now ≡ 0 } {}"
refused 'the code here calls `app::a::Round` `Shape`' \
  "$two use a::Round as Shape; pub fn f(x: &dyn a::Shape) requires { dyn-Shape.side x.now ≡ 0 } {}"
refused 'the code here calls `app::a::Round` `Shape`' \
  "$two use a::Round as Shape; pub fn f() -> impl a::Shape ensures { result-Shape.side result ≡ 0 } { 1u8 } impl a::Shape for u8 { ghost side = { λ _. 0 }; }"
accepted "$two use a::Shape; pub fn f<T: Shape>(x: &T) requires { T-Shape.side x.now ≡ 0 } {}"
accepted "$two pub fn f<T: a::Shape>(x: &T) requires { T-Shape.side x.now ≡ 0 } {}"
accepted "$two use a::Round as Shape; pub fn f<T: a::Shape + Shape>(x: &T) requires { T-Round.side x.now ≡ 0 } {}"
accepted "$two use a::Round as Disk; pub fn f<T: Disk>(x: &T) requires { T-Round.side x.now ≡ 0 } {}"
second='mod b { pub trait Shape { ghost side: { Self → ℕ }; } }'
accepted "$two $second use a::Shape; pub fn f<T: Shape + b::Shape>(x: &T) requires { T-Shape-2.side x.now ≡ 0 } {}"
queue='mod a { pub struct Queue {} unsafe impl<level l> core::marker::Owns for Queue logic l { ghost side: { (ℕ → specs.Model) → specs.Model → Type l };
  ghost Value = { specs.Model }; ghost decode = { λ _ it. it }; ghost definition = { specs.nothing {l} }; } }'
refused 'the code here calls `app::Queue` `Queue`' \
  "$queue pub struct Queue; pub fn f(x: &a::Queue) requires { Queue-ghosts.side this-call.ends x.now } {}"
accepted "$queue pub fn f(x: &a::Queue) requires { Queue-ghosts.side this-call.ends x.now } {}"

# Two things that would share such a name have none.
shapes='mod a { pub trait Shape { ghost side: { Self → ℕ }; } } mod b { pub trait Shape { ghost side: { Self → ℕ }; } }
  impl a::Shape for u8 { ghost side = { λ _. 0 }; } impl b::Shape for u8 { ghost side = { λ _. 1 }; }'
several='`dyn-Shape` could be about several `dyn`s here; make the type of all but one a parameter, as in `P: Shape`'
refused "$several" "$shapes pub fn f(x: &dyn a::Shape, y: &dyn b::Shape) requires { dyn-Shape.side x.now ≡ 0 } {}"
refused "$several" "$shapes pub fn f(x: &dyn b::Shape, y: &dyn a::Shape) requires { dyn-Shape.side x.now ≡ 0 } {}"
refused '`dyn-Shape-2` could be' "$shapes pub fn f(x: &dyn a::Shape, y: &dyn b::Shape) requires { dyn-Shape-2.side y.now ≡ 0 } {}"
accepted "$shapes pub fn f(x: &dyn a::Shape, y: &dyn b::Shape) {}"
accepted "$shapes pub fn f(x: &dyn a::Shape, y: &dyn a::Shape) requires { dyn-Shape.side x.now ≡ dyn-Shape.side y.now } {}"
accepted "$shapes impl b::Shape for &dyn b::Shape { ghost side = { λ it. dyn-Shape.side it.now }; }
  pub fn f<P: b::Shape>(x: &dyn a::Shape, y: &P) requires { dyn-Shape.side x.now ≡ P-Shape.side y.now } {}
  pub fn g(x: &dyn a::Shape, y: &dyn b::Shape) { h(x, &y) } fn h<P: b::Shape>(x: &dyn a::Shape, y: &P) {}"

deep='mod a { pub trait Shape { ghost sides: { ℕ } = { 3 }; } } mod b { pub trait Shape { ghost faces: { ℕ } = { 4 }; } }
  pub trait Solid: b::Shape {}'
refused "$several" "$deep pub fn f(x: &dyn Solid, y: &dyn a::Shape) requires { dyn-Shape.faces ≡ 4 } {}"
refused "$several" "$deep pub fn f(x: &dyn a::Shape, y: &dyn Solid) requires { dyn-Shape.sides ≡ 3 } {}"
accepted "$deep pub fn f(x: &dyn Solid) requires { dyn-Shape.faces ≡ 4 } {}"

pointers='pub fn f(step: fn(u8) -> u8, last: fn(u16) -> u16)'
refused '`the-fn` could be about function pointers of several types here; name one by its parameter, as in `step-fn`' \
  "$pointers requires { (arguments : _) → the-fn.pre step arguments } {}"
accepted "$pointers requires { (arguments : _) → step-fn.pre step arguments } requires more { (arguments : _) → last-fn.pre last arguments } {}"
accepted 'pub fn f(step: fn(u8) -> u8, last: fn(u8) -> u8) requires { (arguments : _) → the-fn.pre step arguments × the-fn.pre last arguments } {}'

refused '`result-Shape` could be about several `impl Shape`s here; write the real type of all but one' \
  "$shapes pub fn f() -> (impl a::Shape, impl b::Shape) ensures { result-Shape.side result.0 ≡ 0 } { (1u8, 1u8) }"
accepted "$shapes pub fn f() -> (impl a::Shape, impl b::Shape) { (1u8, 1u8) }"
stated "$shapes pub fn f() -> (impl a::Shape, u8) ensures { result-Shape.side result.0 ≡ 0 } { (1u8, 1u8) }"

queues='mod a { pub struct Queue<T> { first: T } unsafe impl<level l, T> core::marker::Owns for Queue<T> logic l {
  ghost side: { (ℕ → specs.Model) → specs.Model → Type l }; ghost Value = { specs.Model };
  ghost decode = { λ _ it. it }; ghost definition = { specs.nothing {l} }; } }'
refused '`Queue-ghosts` could be about several `Queue`s here; take all but one by a type parameter' \
  "$queues pub fn f(x: &a::Queue<u8>, y: &a::Queue<u16>) requires { Queue-ghosts.side this-call.ends x.now } {}"
accepted "$queues pub fn f(x: &a::Queue<u8>, y: &a::Queue<u16>) {}"
accepted "$queues pub trait Sided { ghost value: { Self → ℕ }; } impl Sided for a::Queue<u16> { ghost value = { λ _. 0 }; }
  pub fn f<T: Sided>(x: &a::Queue<u8>, y: &T) requires { Queue-ghosts.side this-call.ends x.now } requires more { T-Sided.value y.now ≡ 0 } {}"

# In a closure's clause, its own header counts and its function's too.
refused "$several" "$shapes pub fn f(y: &dyn a::Shape) { let g = |x: &dyn b::Shape| requires { dyn-Shape.side x.now ≡ 0 } {}; }"
refused "$several" "$shapes pub fn f() { let g = |x: &dyn a::Shape, y: &dyn b::Shape| requires { dyn-Shape.side y.now ≡ 0 } {}; }"
refused '`dyn-Shape-2` could be' "$shapes pub fn f(y: &dyn a::Shape) { let g = |x: &dyn b::Shape| requires { dyn-Shape-2.side x.now ≡ 0 } {}; }"
accepted "$shapes pub fn f() { let g = |x: &dyn b::Shape| requires { dyn-Shape.side x.now ≡ 0 } {}; }"
last='requires { (arguments : _) → the-fn.pre last arguments } {}; }'
refused '`the-fn` could be about function pointers of several types here' \
  "pub fn f(step: fn(u8) -> u8) { let g = |last: fn(u16) -> u16| $last"
accepted "pub fn f(step: fn(u8) -> u8) { let g = |last: fn(u8) -> u8| $last"
sided='requires { (ends : _) → Queue-ghosts.side ends x.now } {}; }'
refused '`Queue-ghosts` could be about several `Queue`s here' \
  "$queues pub fn f(y: &a::Queue<u8>) { let g = |x: &a::Queue<u16>| $sided"
accepted "$queues pub fn f(y: &a::Queue<u8>) { let g = |x: &a::Queue<u8>| $sided"

# An impl's name leaves out signs, so nothing in one has a name.
refused "since an impl's name leaves out signs such as \`&\`; write a constant of the module, as in \`const SIZE: u8 = 1;\`" \
  'pub struct S; impl S { pub const SIZE: u8 = 3; } pub fn f(n: u8) requires { n ≡ types.impl-S-SIZE } {}'
refused "since an impl's name leaves out signs such as \`&\`; write that type in the module" \
  'pub struct W<const N: i8>; impl W<1> { pub fn f() { struct S { a: u8 } } } impl W<-1> { pub fn f() { struct S { b: u8 } } }
  pub fn g() requires { (x : types.impl-W-1-f-block-1-S) → x.a ≡ x.a } {}'
accepted 'pub const SIZE: u8 = 3; pub struct S; impl S { pub const SIZE: u8 = SIZE; } pub fn f(n: u8) requires { n ≡ types.SIZE } {}'

# Neither is there a name that the compiler makes and a constant has too.
refused 'has a name that the compiler makes for something else' \
  'pub static X: u8 = 1; pub mod X { pub const id: u8 = 2; pub fn f(n: u8) requires { n ≡ types.X-id } {} }'
refused 'has a name that the compiler makes for something else' \
  'pub struct S; impl S { pub fn g() { trait P { const id: u8; } } } pub fn f(n: u8) requires { n ≡ types.impl-S-g-block-1-P-id } {}'
accepted 'pub static X: u8 = 1; pub mod Y { pub const id: u8 = 2; pub fn f(n: u8) requires { n ≡ types.Y-id } {} }'

# A triple has only its own name, and only `×` joins it with something else.
loose='(λ _ _ _. any_effects) (λ _ x y. x ≤ y) run (λ _ _ _ _. ⊤) } {}'
alone="a triple can't have a path or a name by \`as\`"
refused "$alone" "ghost { from RattleGenerated.Prelude use partial as mine }; pub fn f(a: u8, b: u8) spec { λ run. mine $loose"
refused "$alone" "ghost { from RattleGenerated.Prelude use total as whole }; pub fn f(a: u8, b: u8) spec { λ run. whole $loose"
refused "$alone" "ghost { use RattleGenerated.Prelude as logic }; pub fn f(a: u8, b: u8) spec { λ run. logic.total $loose"
leveled='ghost { use RattleDescriptions.Spec as logic }; pub fn f<level l>(a: u8, b: u8) where logic l spec { λ run.'
loose_at_l='(λ _ _ _. any_effects) (λ _ x y. Lift {0, l} (x ≤ y)) run (λ _ _ _ _. Unit {l}) } {}'
refused "$alone" "$leveled logic.total $loose_at_l"
refused "$alone" "$leveled (logic.total) $loose_at_l"
refused "add \`use RattleGenerated.Prelude\`" "pub fn f(a: u8, b: u8) spec { λ run. RattleGenerated.Prelude.partial $loose"
refused "$alone" "ghost { from RattleGenerated.Prelude use performs_only as only };
  pub fn f(a: u8, b: u8) spec { λ run. only (λ _ x y. any_effects) run } {}"
own='run (λ _ _ _ _. ⊤) }; }'
accepted "ghost { from Rattle.app.specs use partial as whole }; pub trait Any { fn f(a: u8, b: u8)
  spec { λ run. partial (λ _ _ _. any_effects) (λ _ a b. a ≤ whole) $own"
accepted "pub trait Any { fn f(a: u8, b: u8)
  spec { λ run. partial (λ _ _ _. any_effects) (λ _ a b. a ≤ specs.total) $own"
accepted "ghost { use RattleGenerated.Prelude as logic }; pub trait Any { fn f(a: u8, b: u8)
  spec { λ run. partial (λ _ _ _. logic.any_effects) (λ _ a b. a ≤ b) $own"
accepted "pub struct Card { pub total: u8 } pub trait Any { fn f(a: Card, b: u8)
  spec { λ run. partial (λ _ _ _. any_effects) (λ _ a b. a.total ≤ b) $own"

# types.X
refused "\`types.LIMIT\` isn't what the code here calls \`LIMIT\`, which is \`app::window::LIMIT\`; write \`types.window-LIMIT\`" \
  'pub const LIMIT: u8 = 1; mod window { pub const LIMIT: u8 = 2; pub fn f(n: u8) requires { n ≡ types.LIMIT } {} }'
refused 'write `types.window-LIMIT`' \
  'pub const LIMIT: u8 = 1; mod window { pub const LIMIT: u8 = 2; } mod user { use crate::window::LIMIT; pub fn f(n: u8) requires { n ≡ types.LIMIT } {} }'
refused 'write `types.window-LIMIT`' \
  'pub const LIMIT: u8 = 1; mod window { pub const LIMIT: u8 = 2; pub fn f() { let g = |n: u8| requires { n ≡ types.LIMIT } {}; } }'
refused 'no clause can name that one yet' \
  'pub struct SAFE {} const SAFE: &u8 = &3; pub fn f() requires { (x : types.SAFE) → x ≡ x } {}'
refused 'write `types.window-Size`' \
  'pub struct Size(u8); mod window { pub struct Size(u8); pub fn f() requires { (x : types.Size) → x ≡ x } {} }'
refused 'which is `core::cmp::Ordering`; import that one under another name, from `Rattle.core.types`, or if it has an `impl Model`, from `Rattle.core.specs`' \
  'pub struct Ordering(u8); mod window { use core::cmp::Ordering; pub fn f() requires { (x : types.Ordering) → x ≡ x } {} }'
accepted 'pub const LIMIT: u8 = 1; mod window { pub const LIMIT: u8 = 2; pub fn f(n: u8) requires { n ≡ types.window-LIMIT } {} }'
accepted 'pub struct Size(u8); mod window { use crate::Size; pub fn f() requires { (x : types.Size) → x ≡ x } {} }'
accepted 'pub const LIMIT: u8 = 1; mod user { use crate::LIMIT; pub fn f(n: u8) requires { n ≡ types.LIMIT } {} }'

# A trait is no type or value, so `types.NAME` can't be about one. Only a longer name could be, such as `types.Shape-id`.
body='pub enum Body { Absent, Sized(u64), Shape(u64) }'
sized='pub fn f(body: &crate::Body) requires { body.now ≡ types.Sized 1 } {}'
shape='pub fn f(body: &crate::Body) requires { body.now ≡ types.Shape 1 } {}'
accepted "$body $sized"
accepted "$body pub trait Shape {} $shape"
accepted "$body mod a { pub trait Round {} } mod user { use crate::a::Round as Shape; $shape }"
accepted "$body pub mod Sized {} $sized"
accepted "$body macro_rules! Sized { () => {} } $sized"
accepted "$body mod window { pub const Sized: u8 = 2; $sized }"
accepted 'pub const Sized: u8 = 1; mod window { pub fn f(n: u8) requires { n ≡ types.Sized } {} }'
accepted 'pub struct Shape(u8); mod window { pub trait Shape {} pub fn f() requires { (x : types.Shape) → x ≡ x } {} }'
refused "\`types.Sized\` isn't what the code here calls \`Sized\`, which is \`app::Sized\`" "$body pub fn Sized() {} $sized"
refused "\`types.Shape\` isn't what the code here calls \`Shape\`, which is \`app::Shape\`" \
  "$body pub trait Shape {} pub fn Shape() {} $shape"
refused 'write `types.window-item-2-Shape`' \
  'pub const Shape: u8 = 1; mod window { pub trait Shape {} pub const Shape: u8 = 2; pub fn f(n: u8) requires { n ≡ types.Shape } {} }'
refused 'write `types.window-Shape`' "$body mod window { pub struct Shape(u8); $shape }"
refused "\`types.Shape-SIDES\` isn't what the code here calls \`Shape\`, which is \`app::window::Shape\`" \
  'pub mod Shape { pub const SIDES: u8 = 1; } mod window { pub trait Shape { const SIDES: u8; } pub fn f(n: u8) requires { n ≡ types.Shape-SIDES } {} }'

# A module's path in types.
nearer='pub mod window { pub const LIMIT: bool = true; pub struct Size(u8); }'
other='pub mod b { pub mod window { pub const LIMIT: u8 = 2; pub struct Size(u8); }'
says='`types.window-LIMIT` isn'"'"'t what the code here calls `window::LIMIT`, which is `app::b::window::LIMIT`; write `types.b-window-LIMIT`'
refused "$says" "$nearer $other pub fn f() requires { types.window-LIMIT ≡ true } {} }"
refused "$says" "$nearer $other } mod user { use crate::b::window; pub fn f() requires { types.window-LIMIT ≡ true } {} }"
refused 'which is `app::wide::LIMIT`' \
  "$nearer pub mod wide { pub const LIMIT: u8 = 2; } mod user { use crate::wide as window; pub fn f() requires { types.window-LIMIT ≡ true } {} }"
refused 'write `types.window-window-LIMIT`' \
  'pub mod window { pub const LIMIT: bool = true; pub mod window { pub const LIMIT: u8 = 2; } pub fn f() requires { types.window-LIMIT ≡ true } {} }'
refused 'write `types.b-window-Size`' "$nearer $other pub fn f() requires { (x : types.window-Size) → x ≡ x } {} }"
accepted "$nearer $other pub fn f() requires { types.b-window-LIMIT ≡ 2 } {} }"
accepted "$nearer $other } mod user { use crate::window; pub fn f() requires { types.window-LIMIT ≡ true } {} }"
accepted "$nearer $other } pub fn f() requires { types.window-LIMIT ≡ true } {}"
accepted 'pub mod window { pub const LIMIT: bool = true; pub fn window() {} pub fn f() requires { types.window-LIMIT ≡ true } {} }'

# The prelude's words.
refused 'the code here calls `app::min` `min`; no clause can name that one' 'pub fn min() {} pub fn f() requires { min 1 2 ≡ 1 } {}'
refused 'the code here calls `app::List` `List`; write `types.List`' 'pub struct List; pub fn f() requires { List ℕ → ⊤ } {}'
refused '`min` is not in scope' 'mod m { pub fn min() {} } use m::min; pub fn f() requires { min 1 2 ≡ 1 } {}'
refused '`min` is not in scope' 'fn min() {} pub fn f() { let g = |a: u8| requires { min 1 2 ≡ 1 } {}; }'
refused '`min` is not in scope' 'pub fn f() { fn min() {} let g = |a: u8| requires { min 1 2 ≡ 1 } {}; }'
refused '`min` is not in scope' \
  'pub fn f(min: u8) { let g = |a: u8| total_if { min 1 2 ≡ 1 } panics_only_if { min 1 2 ≡ 1 } {}; }'
refused '`min` is not in scope' 'mod m { pub fn min() {} } pub fn f(min: u8) { fn g() requires { min 1 2 ≡ 1 } {} }'
grep -qF 'app::m::min' "$work/errors" && missed 'another `min` is blamed' 'mod m'
refused 'the code here calls `app::Dec` `Dec`; write `types.Dec`' 'pub enum Dec { A } pub fn f() requires { Dec ⊤ → ⊤ } {}'
refused 'the code here calls `app::Unit` `Unit`; write `types.Unit`' 'pub enum Unit { A } pub fn f() requires { Unit {0} → ⊤ } {}'
refused 'the code here calls `app::V` `V`; write `types.V`' \
  'pub struct V; pub fn f() requires { (e : Equiv ℕ ℕ) → ((i : 𝕀) → V i ℕ ℕ e [ ]) → ⊤ } {}'
refused '`V` is a form, not a term' 'pub struct V; pub fn f() requires { (x : V) → ⊤ } {}'
refused 'the code here calls `app::cc` `cc`; no clause can name that one' \
  'pub fn cc() {} pub fn f(a: u8) requires { let it : a ≡ a = cc in ⊤ } {}'
accepted 'pub fn f<V>(x: &V) requires { (y : V) → y ≡ y } {}'
accepted 'pub struct V; pub fn f<V>(x: &V) requires { (y : V) → y ≡ y } {}'
accepted 'pub fn cc() {} pub fn f(cc: u8) requires { cc ≡ 5 } {}'
accepted 'ghost { from Rattle.app.specs use Decided }; pub enum Dec { A } pub fn f() requires { Decided ⊤ → ⊤ } {}'
accepted 'use core::cmp::min; pub fn f() requires { min 1 2 ≡ 1 } {}'
accepted 'ghost { from std.List use List as Seq }; pub struct List; pub fn f() requires { Seq ℕ → ⊤ } {}'

# An import of a module.
brought='ghost { use Rattle.app.specs.Numbers as double };'
hides='`double`, which hides an import of that name; give the import another one'
for run in prove prove_program; do
  refused "the code here calls \`app::double\` $hides" \
    "$brought pub fn double() {} pub fn f() requires { double.five ≡ 5 } {}" $run
  refused "the code here calls \`app::double\` $hides" \
    "$brought pub fn double() {} pub fn f() { let g = |a: u8| requires { double.five ≡ a } {}; }" $run
  refused "$hides" "$brought pub fn f() { fn double() {} let g = |a: u8| requires { double.five ≡ a } {}; }" $run
done
refused "the code here calls \`app::f::block-1::double\` $hides" "$brought pub fn double() {}
  pub fn f(double: (u8, u8)) requires { double.0 ≡ 5 } { fn double() {} fn g() requires { double.five ≡ 5 } {} }"
accepted 'ghost { use Rattle.app.specs.Numbers as numbers }; pub fn double() {} pub fn f() requires { numbers.five ≡ 5 } {}'
accepted "$brought pub fn f() requires { double.five ≡ 5 } {}"
for program in \
  'pub struct Point { pub x: u8 } pub fn f() requires { Point.x ≡ 5 } {}' \
  'pub enum Color { Red, Blue(u8) } pub fn f(c: &Color) requires { c.now ≡ Color.Blue 1 } {}' \
  "mod a { $brought pub fn g() requires { double.five ≡ 5 } {} }
    pub fn double() {} pub fn f() requires { double.five ≡ 5 } {}"; do
  refused 'no module, record or data type' "$program"
  if grep -qF 'hides an import' "$work/errors"; then
    missed 'told of an import that it lacks' "$program"
  fi
done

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

# An impl's parameters.
refused 'the trait calls another parameter `b`' \
  'pub trait A { fn f(&self, a: u8, b: u8) requires { a ≤ b }; } impl A for u8 { fn f(&self, b: u8, a: u8) {} }'
refused 'the trait calls another parameter `b`' \
  'pub trait A { fn f(&self, a: u8, b: u8, c: u8) requires { a ≤ b }; } impl A for u8 { fn f(&self, b: u8, c: u8, a: u8) total_if { a ≤ b } {} }'
accepted 'pub trait A { fn f(&self, a: u8, b: u8) requires { a ≤ b }; } impl A for u8 { fn f(&self, c: u8, b: u8) {} }'
accepted 'pub trait A { fn f(&self, a: u8, b: u8); } impl A for u8 { fn f(&self, b: u8, a: u8) {} }'
refused 'the trait calls another parameter `M`' \
  'pub trait A { fn f<const N: usize, const M: usize>(&self) requires { N ≤ M }; } impl A for u8 { fn f<const M: usize, const N: usize>(&self) {} }'
refused 'the trait calls another parameter `U`' \
  'pub trait Shape { ghost side: { ℕ }; } pub trait A { fn f<T: Shape, U: Shape>(&self) requires { T-Shape.side ≤ U-Shape.side }; } impl A for u8 { fn f<U: Shape, T: Shape>(&self) {} }'
refused "the trait calls another parameter \`'b\`" \
  "pub trait A { fn f<'a, 'b>(&self, x: &'a u8, y: &'b u8) requires { x.now ≤ y.now }; } impl A for u8 { fn f<'b, 'a>(&self, x: &'b u8, y: &'a u8) {} }"
refused 'the trait calls another parameter `M`' \
  'pub trait A<const N: usize, const M: usize> { fn f(&self) requires { N ≤ M }; } impl<const M: usize, const N: usize> A<M, N> for u8 { fn f(&self) {} }'
accepted "pub trait A { fn f<'a>(&self, a: &'a u8, b: u8) requires { a.now ≤ b }; } impl A for u8 { fn f<'b>(&self, a: &'b u8, c: u8) {} }"
accepted 'pub trait A<const N: usize, const M: usize> { fn f<T>(&self) requires { N ≤ M }; } impl<const N: usize, const K: usize> A<N, K> for u8 { fn f<U>(&self) {} }'

# A closure's clause.
refused "in a closure's clause, \`Self\` would be the closure's own type" \
  'pub struct S(u8); impl S { fn f(&self) { let a = 1u8; let g = move |n: u8| requires { (x : Self) → x ≡ x } { let b = a; }; } }'
accepted 'pub struct S(u8); impl S { fn f(&self) requires { (x : Self) → x ≡ x } { let g = move |n: u8| requires { (x : types.S) → x ≡ x } {}; } }'

# IO with no limit.
refused 'write `always io { ⊤ }` to allow any IO' 'pub fn f() ensures io { io.new ≡ io.old } {}'

# A tuple of one is its content.
refused 'leave that tuple out, or make it a struct' \
  'pub fn f() { let g = |t: ((u8, u8),)| requires { t.0 ≡ 1 } {}; }'
refused 'leave that tuple out, or make it a struct' \
  'pub struct S<T> { pub t: T } pub fn f() { let g = |s: &S<((u8, u8),)>| requires { s.now.t.0 ≡ 1 } {}; }'
accepted 'pub fn f() { let g = |t: (u8,), p: (u8, u8)| requires { p.0 ≡ t } {}; }'

# What a `dyn` hides has no name.
refused 'take a type parameter with that bound' 'pub fn f(heap: &dyn core::alloc::Allocator) {}'
accepted 'pub fn f<A: core::alloc::Allocator>(heap: &A) {}'
for owned in 'fown Self-name' 'fown Self-source.name' 'fown «Self-name»' 'fown «Self-source».name' 'owned_as ⦃name = Self-name⦄'; do
  heap="ghost { from RattleOwnership.Formula use fown }; ghost { from Rattle.app.specs use owned_as };
    pub trait Heap { fn open(&self) ensures* { $owned self-model self-mir }; }"
  refused 'take a type parameter with that bound' "$heap pub fn f(heap: &dyn Heap) {}"
  accepted "$heap pub fn f<H: Heap>(heap: &H) {}"
done

# An open type at a lifetime that no `for<..>` of its bound has.
open="pub trait Parse<'a, 'b> { type Out; } pub trait Sink<T> { ghost takes: { Self → ℕ }; }"
refused 'only if its own `for<..>` binds each of those lifetimes' \
  "$open pub fn f<'b, P: for<'x, 'y> Parse<'x, 'y>, S: for<'a> Sink<<P as Parse<'a, 'b>>::Out>>(s: &S, b: &'b u8) requires { S-Sink.takes s.now ≡ 1 } {}"
accepted \
  "$open pub fn f<P: for<'x, 'y> Parse<'x, 'y>, S: for<'a, 'b> Sink<<P as Parse<'a, 'b>>::Out>>(s: &S) requires { S-Sink.takes s.now ≡ 1 } {}"

# A crate's contracts step leaves this error to its theorem step, so a crate above it hears of that one.
two='pub trait Shape { ghost side: { Self → ℕ }; fn sides(&self) -> u8 ensures { result ≡ side self.now }; }
  pub const LIMIT: u8 = 1; mod window { pub const LIMIT: u8 = 2; pub fn f(n: u8) requires { n ≡ types.LIMIT } {} }'
echo 'pub struct S; impl app::Shape for S { ghost side = { λ _. 1 }; fn sides(&self) -> u8 { 1 } }
  pub fn f<T: app::Shape>(x: &T) requires { T-Shape.side x.now ≡ 1 } {}' > "$work/top.rt"
above() {
  state "$1" && step interface app --interface "$work/core.interface" "$work/app.rt" &&
    proving_step contracts top "${below[@]}" --interface "$work/app.interface" --contracts "$work/app.contracts" "$work/top.rt"
}
if above "$two" 2> "$work/errors"; then
  missed 'accepted above a refused crate' "$two"
elif ! grep -qF 'the contracts of `app`, which this crate needs, have an error; build `app` by itself' "$work/errors"; then
  missed 'refused above a refused crate, but not with its name' "$two"
fi
above "${two/types.LIMIT/types.window-LIMIT}" 2> "$work/errors" || missed 'refused above a sound crate' "$two"

if ((misses)); then
  echo "$misses programs were not judged as expected"
  exit 1
fi
