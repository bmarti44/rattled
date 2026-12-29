#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: the interface step says that a proof follows, a table of limits that misleads,
# members that have to stand in their impl, and names that no file may have. The logic comes as the build checked it.

# A ghost member that an impl leaves out comes from specs/Impls.antt or from proofs/Impls.antt.
source "$(dirname "$0")/steps.sh"
library=lib

# A library of an author's own, as `rattle_logic` adds one.
mkdir -p "$work/dozens"
printf 'from Prim.Native.Nat use ℕ\nabbrev pub dozen : ℕ\ndozen = 12\n' > "$work/dozens/Lib.antt"
{
  cat "$LOGIC_HASHES"
  bash "$(dirname "$0")/../../bazel/hash_library.sh" Dozens "$work/dozens" Lib.antt
} > "$work/hashes"
logic=(--logic-hashes "$work/hashes" "${libraries[@]}" --logic "Dozens=$work/dozens")

proving_step() {
  step "$@" "${logic[@]}" --checked-logic "$work/lib.logic" --untracked
}

# An antt file of a crate, with this text after the usual imports.
antt() {
  printf 'from Prim.Native.Nat use ℕ, ◌≤◌\nfrom std.Bool use Bool, false, true\nfrom std.Path use refl, ◌≡◌\n%s\n' "$2" > "$work/$1.antt"
  echo "$work/$1.antt"
}

tactic='pub at_least_zero : (n : ℕ) → 0 ≤ n
at_least_zero _ = omega
pub ruleset default_tactic = (at_least_zero)'

# prove CRATE SOURCE MEMBERS ANSWERS DEPENDENCY..., with $specs in specs/Lib.antt.
prove() {
  local source=("$work/$1.rt") below=() name
  for name in "${@:5}"; do
    source+=(--interface "$work/$name.interface")
    below+=(--contracts "$work/$name.contracts")
  done

  echo "$2" > "$work/$1.rt"
  local files=(
    --antt "Lib.antt=$(antt "$1-specs" "${specs:-}")"
    --antt "Impls.antt=$(antt "$1-members" "$3")"
    --antt "../proofs/Impls.antt=$(antt "$1-answers" "$4")"
  )
  step interface "$1" --unchecked "${source[@]}" &&
    proving_step contracts "$1" "${source[@]}" "${below[@]}" "${files[@]}" &&
    proving_step theorem "$1" "${source[@]}" "${below[@]}" --contracts "$work/$1.contracts" \
      --antt "Lib.antt=$(antt proofs "$tactic")"
}

# refused MESSAGE COMMAND...
refused() {
  if ! fails "${@:2}" || ! grep -qF -- "$1" "$work/errors"; then
    echo "expected the refusal: $1"
    cat "$work/errors"
    exit 1
  fi
}

# app SOURCE MEMBERS ANSWERS
app() {
  local it='from Rattle.app.types use It'
  prove app "use lib::*; pub struct It; $1" "$it"$'\n'"$2" "$it"$'\n'"$3" lib
}

cp -RL "$CHECKED_LOGIC/." "$work/lib.logic" # so that this checks only the added library
chmod -R u+w "$work/lib.logic"
step logic lib "${logic[@]}"
prove lib '#[lang = "prelude"] pub mod prelude {}
  pub trait Score {
      ghost value: { Self → ℕ };
      ghost is_small: { (x : Self) → value x ≤ 9 };
      fn score(&self) -> u8 ensures { result ≡ value self.now };
  }
  pub trait Guarded {
      ghost pre: { Self → Bool };
      ghost is_stable: { pre ≡ pre };
      fn run(&self) -> u8 requires { pre self.now ≡ true } ensures { result ≡ 1 };
  }
  pub trait Lenient {
      ghost pre: { Self → Type 0 } = { λ _. ⊤ };
      fn run(&self) -> u8 requires { pre self.now } ensures { result ≡ 1 };
  }
  pub trait Quiet {
      ghost shows: { Self → Type 0 } = { λ _. ⊤ };
      fn run(&self) ensures { shows self.now } {}
  }
  pub trait Roomy { ghost room: { Self → (n : ℕ) × (7 ≤ n) }; }
  pub trait Grows: Roomy { fn next(&self) -> u8 ensures { result ≤ (Self-Roomy.room self.now).0 }; }
  pub trait Two {
      ghost one: { Self → ℕ };
      ghost other: { Self → ℕ };
      fn run(&self) ensures { one self.now ≡ other self.now };
  }
  pub trait Rated { ghost rate: { Self → ℕ }; }' '' ''

# member WORDS TRAIT NAME TYPE BODY
member() { printf '%s impl-%s-for-It-%s : It → %s\nimpl-%s-for-It-%s _ = %s\n' "$1" "$2" "$3" "$4" "$2" "$3" "$5"; }

# The second space gets an answer past the hint about abbreviations, so that only antt can refuse it.
picked() { member 'abbrev  pub' "$@"; }

score='impl Score for It { fn score(&self) -> u8 { 7 } }'
value() { member 'abbrev pub' Score value ℕ "$1"; }
law() { member pub Score is_small "$1 ≤ 9" omega; }

# Each missing member is named, even though nothing uses the impl.
refused 'owes `Score`'"'"'s `value: Self → ℕ`' app "$score" '' ''
grep -qF 'export `impl-Score-for-It-is_small` from' "$work/errors"
refused 'move it to specs/Impls.antt' app "$score" '' "$(value 7; law 7)"

# A comment declares nothing, and only the source and the specs can make a private constant visible.
app "$score" "$(value 7)" "$(law 7)
-- abbrev pub impl-Score-for-It-is_small : an earlier try"
app "$score" "pub from Prim.Native.Nat use suc -- and not impl-Score-for-It-other
$(value 7)" "$(law 7)"
specs='{- No It-first_value -} -- or It-first_values' app '' '' ''
refused 'SECRET' app 'const SECRET: u8 = 7;' '' 'from Rattle.app.types use SECRET'
app 'const SECRET: u8 = 7;' 'from Rattle.app.types use SECRET' 'from Rattle.app.types use SECRET'

# A false law, a true one that isn't the trait's, and a function that the method doesn't compute.
refused 'omega' app "$score" "$(value 10)" "$(law 10)"
refused 'expected type' app "$score" "$(value 10)" "$(law 7)"
refused 'goal' app "$score" "$(value 8)" "$(law 8)"

# An answer can't rest on the contracts that it fills, and no spec or clause can name one.
refused 'contracts' app "$score" "$(value 7)" "from Rattle.app.contracts use impl-Score-for-It-members
$(law 7)"
seven=$'abbrev pub seven : ℕ\nseven = 7\n'
specs='from Rattle.app.crate.impl_proofs use seven' refused 'impl_proofs' app "$score" "$(value 7)" "$seven$(law 7)"
refused 'impl_proofs' app "$score" "from Rattle.app.crate.impl_proofs use seven
$(value seven)" "$seven$(law 7)"
refused 'Rattle' app "$score pub fn f() -> u8 ensures { result ≡ Rattle.app.crate.impl_proofs.seven } { 7 }" \
  "$(value 7)" "$seven$(law 7)"

# Each of these proves if a spec gives the member, and not if a proof does.
guarded='impl Guarded for It { ghost is_stable = { specs.same }; fn run(&self) -> u8 { 2 } }'
same=$'pub same : {A : Type 0} {x : A} → x ≡ x\nsame = refl'
specs=$same app "$guarded" "$(picked Guarded pre Bool false)" ''
specs=$same refused 'goal' app "$guarded" '' "$(picked Guarded pre Bool false)"

grows='impl Roomy for It {} impl Grows for It { fn next(&self) -> u8 { 255 } }'
room=$(picked Roomy room '(n : ℕ) × (7 ≤ n)' '(999, omega)')
app "$grows" "$room" ''
refused 'goal' app "$grows" '' "$room"

both=$(picked Two one ℕ 0; picked Two other ℕ 0)
app 'impl Two for It { fn run(&self) {} }' "$both" ''
refused 'goal' app 'impl Two for It { fn run(&self) {} }' '' "$both"

# A spec that isn't found doesn't let a proof's function stand in, and one that is found wins.
specs="from Rattle.app.types use It
$(value 8)" refused 'expected type' app "$score" '' "$(picked Score value ℕ 7; law 7)"
refused 'goal' app "$score" "$(value 8)" "$(picked Score value ℕ 7; law 8)"

# Neither an answer's type nor an instance in proofs/ fills an argument of a ghost line.
open='impl Guarded for It { ghost pre = { specs.always }; fn run(&self) -> u8 { 2 } }'
stable='abbrev pub no : It → Bool
no _ = false
pub impl-Guarded-for-It-is_stable : no ≡ no
impl-Guarded-for-It-is_stable = refl'
specs=$'abbrev pub always : {b : Bool} {A : Type 0} → A → Bool\nalways {b} _ = b' \
  refused 'implicit argument {b}' app "$open" '' "$stable"
specs='pub record Choice : Type 0 where
  pub it : Bool
abbrev pub always : ⦃c : Choice⦄ {A : Type 0} → A → Bool
always ⦃c⦄ _ = c.it' refused 'instance' app "$open" '' "from Rattle.app.specs use Choice
instance pub chosen : Choice
chosen = record { it = false }
$stable"

# A spec replaces a default, for the impl and for its clients. A proof doesn't, even if a comment in the spec names it.
lenient='impl Lenient for It { fn run(&self) -> u8 { 2 } }'
never=$(picked Lenient pre 'Type 0' ⊥)
refused 'goal' app "$lenient" '' "$never"
refused 'impl-Lenient-for-It-pre' app "$lenient" '-- as impl-Lenient-for-It-pre' "$never"
app "${lenient/2/1}" "$never" ''
refused 'run-requires' prove client 'use lib::Lenient; pub fn f(it: &app::It) -> u8 { it.run() }' '' '' lib app

# It counts as a ghost line does, beside a default body that needs the default.
refused 'write that method here too' app 'impl Quiet for It {}' "$(picked Quiet shows 'Type 0' ⊥)" ''

# No spec is ignored: one that is re-exported, private, misspelled, beside a ghost line, or for an impl that has moved.
specs="from Rattle.app.types use It
$never" app "$lenient" 'pub from Rattle.app.specs use impl-Lenient-for-It-pre' ''
refused 'impl-Lenient-for-It-pre' app "${lenient/2/1}" "${never/ pub/}" ''
refused 'no written impl' app "${lenient/2/1}" "${never//-pre/-per}" ''
refused 'no written impl' app "${lenient/2/1}" 'pub from Rattle.app.specs use impl-Lenient-for-It-per' ''
specs="from Rattle.app.types use It
${never//-pre/-per}" refused 'no written impl' app "${lenient/2/1}" 'unfoldable pub from Rattle.app.specs use impl-Lenient-for-It-per' ''
specs="from Rattle.app.types use It
${never//-pre/-per}" refused 'no written impl' app "${lenient/2/1}" 'pub  from Rattle.app.specs use impl-Lenient-for-It-per' ''
specs="from Rattle.app.types use It
${never//-pre/-per}" refused 'no written impl' app "${lenient/2/1}" $'unfoldable\n  pub from Rattle.app.specs use impl-Lenient-for-It-per' ''
specs="from Rattle.app.types use It
${never//-pre/-per}" refused 'no written impl' app "${lenient/2/1}" $'pub use Rattle.app.specs.{\n\n-- a comment\n  impl-Lenient-for-It-per}' ''
specs="from Rattle.app.types use It
${never//-pre/-per}" refused 'no written impl' app "${lenient/2/1}" $'mod _ where\n  pub from Rattle.app.specs use impl-Lenient-for-It-per' ''
specs="mod specs (n : ℕ) where
from Rattle.app.types use It
${never//-pre/-per}" refused 'no written impl' app "${lenient/2/1}" 'pub use(Rattle.app.specs 3).{impl-Lenient-for-It-per}' ''
specs="from Rattle.app.types use It
$never" refused 'the glob of' app "${lenient/2/1}" 'pub from Rattle.app.specs use *' ''
refused 'no written impl' app 'impl Lenient for It { ghost pre = { λ _. ⊤ }; fn run(&self) -> u8 { 1 } }' "$never" ''
refused 'no written impl' app 'pub mod m { impl lib::Rated for crate::It {} }' "$(picked Rated rate ℕ 8)" \
  "$(picked Rated rate ℕ 7 | sed 's/impl-/m-impl-/')"

# Only their order would tell the members of two impls with one name apart, so those stand in the impls.
for both in 'impl Rated for It {} impl Rated for &It {}' 'impl Rated for It {} impl Rated for &It { ghost rate = { λ _. 8 }; }' \
  'impl Rated for &It {} impl Rated for It { ghost rate = { λ _. 8 }; }'; do
  refused '`impl-Rated-for-It-rate` has to stand in its impl, as `ghost rate = { .. };`' app "$both" "$(picked Rated rate ℕ 7)" ''
done
refused 'write `ghost rate = { .. };` in it, or export `impl-Rated-for-It-rate`' app 'impl Rated for It {} impl Rated for &It {}' '' ''
app 'impl Rated for It { ghost rate = { λ _. 7 }; } impl Rated for &It { ghost rate = { λ _. 8 }; }' '' ''

# A file of the specs would have the bits of a signed parameter.
signed='pub struct At<const N: i8>;'
at='from Rattle.app.types use At
abbrev pub impl-Rated-for-At-N-rate : (N : ℕ) → At → ℕ
impl-Rated-for-At-N-rate N _ = N'
refused 'only the bits of the impl'"'"'s signed parameter, so `-5i8` is 251' app "$signed impl<const N: i8> Rated for At<N> {}" "$at" ''
app "$signed impl<const N: i8> Rated for At<N> { ghost rate = { λ _. 7 }; }" '' ''
app "${signed/i8/u8} impl<const N: u8> Rated for At<N> {}" "$at" ''

# No name in a file may pass for a library's.
refused "\`std\` begins a library's path, so an import can't have that name" app '' 'use Rattle.app.types as std' ''
refused "\`std\` begins a library's path, so an import can't have that name" app '' '' 'use Rattle.app.types as std'
specs='from std.Path use refl as Rattle' refused "\`Rattle\` begins a library's path" app '' '' ''
specs='from std.Path use refl as standard -- not as std' app '' '' ''
refused "\`Dozens\` begins a library's path, so an import can't have that name" app '' 'use Rattle.app.types as Dozens' ''
specs='from Dozens use dozen as twelve' app '' '' ''

# A client's contract learns nothing from a dependency's proofs, by either name.
rated='pub fn f(it: &app::It) -> u8 ensures { result ≡ (specs.rated {0}).rate it.now } { 7 }'
alias='pub from Rattle.app.contracts use impl-Rated-for-It-members as rated'
app 'impl Rated for It {}' "$(picked Rated rate ℕ 7)" ''
specs=$alias prove client "$rated" '' '' lib app
app 'impl Rated for It {}' '' "$seven$(picked Rated rate ℕ seven)"
specs=$alias refused 'goal' prove client "$rated" '' '' lib app
specs=$'pub from Rattle.app.crate use -- a comment\n  impl_proofs.seven' \
  refused 'impl_proofs' prove client '' '' '' lib app

# Editing a member changes the contracts that clients read.
client='use lib::Score;
  pub fn f(it: &app::It) -> u8 ensures { result ≡ 7 } { it.score() }'
app "$score" "$(value 7)" "$(law 7)"
prove client "$client" '' '' lib app
app "${score/7/8}" "$(value 8)" "$(law 8)"
refused 'goal' prove client "$client" '' '' lib app

# A file that a step finds by its path has no other path that the step would miss.
echo 'mod loud { pub fn g() {} } pub mod quiet { pub fn f() { crate::loud::g() } }' > "$work/app.rt"
table=$(antt table 'from Prim.Native.String use String
from RattleDescriptions.Mode use Allowance, no_more, unrestricted
from std.List use List, [], ◌∷◌
abbrev pub allowances {𝓁} : List (String × Allowance {𝓁})
allowances = [
  ("quiet", no_more),
]')

# whole ARGUMENT..., which checks the contracts in the theorem's step.
whole() {
  proving_step theorem app "$work/app.rt" --interface "$work/lib.interface" --contracts "$work/lib.contracts" "$@"
}

# limited PATH
limited() { whole --spec "Lib.antt=$(antt root 'pub mod Allows')" --spec "$1=$table"; }

whole
refused 'effects' limited Allows.antt
refused 'has to be specs/Allows.antt' limited Allows/Lib.antt
refused "isn't a module's path" limited Allows.Lib.antt

fake=$(antt fake $'pub anything : ℕ\nanything = 7')
for name in std Rattle RattleLemmas Dozens; do
  refused "\`$name\` begins a library's path, so a module can't have that name" whole --spec "Lists/$name.antt=$fake"
  refused "\`$name\` begins a library's path, so a module can't have that name" whole --antt "Lists/$name.antt=$fake"
done
whole --antt "Lib.antt=$(antt root 'mod standard')" --antt "standard.antt=$fake"

unowed=$(antt unowed $'abbrev pub impl-Rated-for-It-rate : ℕ\nimpl-Rated-for-It-rate = 7')
refused 'no written impl' whole --spec "Impls/Lib.antt=$unowed"
refused "isn't a module's path" whole --spec "Impls.Lib.antt=$unowed"
refused "isn't a module's path" whole --spec "../proofs/Impls.antt2.antt=$unowed"
refused "isn't a module's path" whole --spec "../proofs/Other.antt=$unowed"
refused "isn't a module's path" whole --antt "Impls.antt2.antt=$unowed"
refused "isn't a module's path" whole --spec "../lemmas/Other.Lib.antt=$unowed"
refused "isn't a module's path" whole --antt "../lemmas/Other.antt=$unowed"
refused 'has to be specs/Allows.antt' whole --antt "Allows.antt=$table"
refused 'has to be specs/Allows.antt' proving_step contracts app "$work/app.rt" --interface "$work/lib.interface" \
  --contracts "$work/lib.contracts" --tests --antt "ForTests/Allows.antt=$table"

# antt checks what the compiler reads of the table, so no other list or meaning can lift a limit.
sed 's/"quiet", no_more/"quiet", unrestricted/' "$table" > "$work/lifted.antt"
table=$work/lifted.antt limited Allows.antt
sed 's/no_more, unrestricted$/no_more as unrestricted/' "$work/lifted.antt" > "$work/renamed.antt"
table=$work/renamed.antt refused "aren't those of" limited Allows.antt
printf 'abbrev pub others {𝓁} : List (String × Allowance {𝓁})\nothers = [\n  ("quiet::f", unrestricted),\n]\n' >> "$table"
refused 'must have its entries' limited Allows.antt

# The entries can't be in another file, whether all of them or some.
sed 's/allowances/more/' "$work/lifted.antt" > "$work/more.antt"

# elsewhere LIST
elsewhere() {
  local text='from Prim.Native.String use String
from Rattle.app.specs.Limits use more
from RattleDescriptions.Mode use Allowance, unrestricted
from std.List use List, [], ◌++◌, ◌∷◌
abbrev pub allowances {𝓁} : List (String × Allowance {𝓁})
allowances = '
  whole --spec "Lib.antt=$(antt root $'pub mod Allows\npub mod Limits')" --spec "Limits.antt=$work/more.antt" \
    --spec "Allows.antt=$(antt passed "$text$1")"
}

refused 'must have its entries' elsewhere more
refused "aren't those of" elsewhere $'[\n  ("loud", unrestricted),\n] ++ more'

# A path has to have a function, and a type's name isn't its impl's.
echo 'pub struct It(pub u8); impl It { pub fn f(&self) {} } pub mod quiet { pub fn f() {} }' > "$work/app.rt"

# listing PATH
listing() {
  sed "s/\"quiet\", unrestricted/\"$1\", no_more/; s/, unrestricted$//" "$work/lifted.antt" > "$work/listing.antt"
  table=$work/listing.antt limited Allows.antt
}

listing quiet
listing impl-It
refused '`quite` has no function' listing quite
refused '`qui` has no function' listing qui
refused '`It` is a type; its methods are under paths like' listing It

# freeing PATH
freeing() {
  sed "s/\"quiet\"/\"$1\"/" "$work/lifted.antt" > "$work/freeing.antt"
  table=$work/freeing.antt limited Allows.antt
}

# A line with no limit may be for another build's code.
freeing tests

# A line for an impl is for each impl with its name, and has no count. A method with no body has no limit.
echo 'pub struct It(pub u8); impl It { pub fn f(&self) {} } impl It { pub fn g(&self) {} } pub trait Can { fn h(&self); }' > "$work/app.rt"
listing impl-It
listing impl-It::g
refused '`impl-It-2` has the count that tells impls with one name apart; write `impl-It`' listing impl-It-2
refused 'write `impl-It::g`' listing impl-It-2::g
refused 'write `impl-It`' freeing impl-It-2
refused '`impl-It-3` has no function' listing impl-It-3
refused '`Can` has no function' listing Can
can='pub fn loud() {} pub trait Can { fn f(&self); } pub struct S;'
for both in 'impl Can for S { fn f(&self) {} } impl Can for &S { fn f(&self) { loud() } }' \
  'impl Can for S { fn f(&self) { loud() } } impl Can for &S { fn f(&self) {} }'; do
  echo "$can $both" > "$work/app.rt"
  whole
  refused 'effects' listing impl-Can-for-S
done

# Nor does a line have the count of a block, which changes when the blocks are swapped.
echo 'pub fn loud() {} pub fn run() { { fn g() { loud() } g() } { fn g() {} g() } }' > "$work/app.rt"
refused '`run::block-2::g` has the count that tells the blocks of one function apart; write `run`' listing run::block-2::g
refused 'write `run`' freeing run::block-1::g
refused 'effects' listing run
echo 'pub fn run() { { fn g() {} g() } { fn g() {} g() } }' > "$work/app.rt"
listing run
echo 'pub fn run() { trait Can { fn both<T>(&self, _it: &T) {} } }' > "$work/app.rt"
refused 'move it out of `run` and give it a line of its own, or give `run` the line `("run", unrestricted)`' listing run

# A header may end in a number itself.
echo 'pub trait Can { fn f(&self); } pub struct Word<const N: usize>; impl Can for Word<8> { fn f(&self) {} }' > "$work/app.rt"
listing impl-Can-for-Word-8
refused '`impl-Can-for-Word` has no function' listing impl-Can-for-Word
echo 'pub trait Can { fn f(&self); } pub struct Word<const N: usize>;
  impl Can for Word<8> { fn f(&self) {} } impl Can for &Word<8> { fn f(&self) {} }' > "$work/app.rt"
listing impl-Can-for-Word-8
refused 'write `impl-Can-for-Word-8`' listing impl-Can-for-Word-8-2
echo 'pub trait Can { fn h<T>(&self, it: &T); }' > "$work/app.rt"
refused '`Can` has no function' listing Can

# Functions that no line can limit need one that says so, unless their own contract does.
sed 's/("quiet", unrestricted)/("", no_more),\n  ("main", unrestricted)/' "$work/lifted.antt" > "$work/main.antt"
echo 'fn main() {}' > "$work/app.rt"
refused "the table can't limit \`main\`" listing ''
refused "the table can't limit \`main\`" listing main
table=$work/main.antt limited Allows.antt
echo 'fn main() spec { λ run. limited_to (λ _. no_effects) this-clauses run } {}' > "$work/app.rt"
listing ''
echo 'pub trait Can { fn both<T>(&self, _it: &T) {} }' > "$work/app.rt"
refused "the table can't limit \`Can::both\`" listing ''
echo 'pub trait Can { #[never_panics] fn both<T>(&self, _it: &T) {} }' > "$work/app.rt"
listing ''

# So a line for a function whose own contract says more would limit nothing, nor would one that longer lines cover.
wide='λ run. partial (λ _. any_effects) (λ _. ⊤) run (λ _ _. ⊤)'
echo "pub fn loud() {} pub fn run() spec { $wide } { loud() }" > "$work/app.rt"
refused '`run` has no function to limit' listing run
echo 'pub fn loud() {} fn main() spec { λ run. limited_to (λ _. any_effects) this-clauses run } { loud() }' > "$work/app.rt"
refused '`main` has no function to limit' listing main
echo 'pub mod m { unsafe extern "C" { pub safe fn getpid(); } }' > "$work/app.rt"
refused '`m` has no function to limit' listing m
echo 'pub mod quiet { pub fn f() {} }' > "$work/app.rt"
sed 's/("quiet", unrestricted)/("quiet", no_more),\n  ("quiet::f", no_more)/; s/, unrestricted$//' "$work/lifted.antt" > "$work/longer.antt"
table=$work/longer.antt refused '`quiet` has no function to limit' limited Allows.antt

# A default that an impl inherits has the trait's limit, so a line that names the impl or the method can't allow less.
echo 'pub fn loud() {} pub struct S; pub trait Can { fn g(&self); fn f(&self) { loud() } }
  impl Can for S { fn g(&self) {} }' > "$work/app.rt"
refused 'the default that the impl inherits as `impl-Can-for-S::f` has `unrestricted`' listing impl-Can-for-S
refused 'the default that the impl inherits as `impl-Can-for-S::f` has `unrestricted`' listing impl-Can-for-S::f
listing impl-Can-for-S::g
sed 's/("quiet", unrestricted)/("impl-Can-for-S", no_more),\n  ("impl-Can-for-S::f", unrestricted)/' "$work/lifted.antt" > "$work/inherited.antt"
table=$work/inherited.antt limited Allows.antt
sed 's/("quiet", unrestricted)/("Can::f", no_more),\n  ("impl-Can-for-S", no_more)/; s/, unrestricted$//' "$work/lifted.antt" > "$work/both.antt"
sed 's/{ loud() }/{ self.g() }/' "$work/app.rt" > "$work/calm.rt" && mv "$work/calm.rt" "$work/app.rt"
table=$work/both.antt limited Allows.antt

# A line for a trait would limit only the bodies in it, and not those of its impls, so it names a method.
echo 'pub trait Can { fn h(&self); fn both(&self) { self.h() } }' > "$work/app.rt"
refused '`Can` has no function of its own to limit, as it is a trait' listing Can
listing Can::both
freeing Can
echo 'pub fn loud() {} pub trait Can { fn both(&self) {} } pub struct S; impl Can for S { fn both(&self) { loud() } }' > "$work/app.rt"
refused '`Can` has no function of its own to limit, as it is a trait' listing Can
listing Can::both

# A line is for one thing. What is in a function's own body doesn't count.
for other in 'pub mod run { pub fn f() {} }' 'pub struct run { pub it: u8 }' 'pub trait run { fn f(&self) {} }'; do
  echo "pub fn run() {} $other" > "$work/app.rt"
  refused '`run` is a function and also' listing run
  refused '`run` is a function and also' freeing run
done
echo 'pub fn run() { struct It; impl It { fn f(&self) {} } fn g() {} It.f(); g() }
  pub mod other { pub fn run() {} }' > "$work/app.rt"
listing run
