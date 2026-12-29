#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Edits of specs/ and proofs/, of a macro and of `main` in a process that goes on. No function's key has the text of an
# author's file, so nothing is made anew: antt checks the kept proofs against the new text, with each tactic in them.
# If one fails, its function's proof is made anew before anyone is told, and the error is the one that a new process
# gives. An error in proofs/ may come from any kept proof that the files there name. Those are made anew, and if they
# are the same as before, the error stands. Otherwise the next check goes without any kept proof.
source "$(dirname "$0")/session.sh"

specs=$work/Specs.antt
invariants=$work/Invariants.antt
proofs=$work/Proofs.antt
theorem+=(--spec "Lib.antt=$specs" --antt "Invariants.antt=$invariants" --antt "Lib.antt=$proofs")

cat > "$specs" <<'END'
from Prim.Native.Nat use ℕ, ◌≤◌, ◌<◌
-- first
abbrev pub IsBelow : ℕ → ℕ → Type 0
IsBelow a b = a ≤ b
abbrev pub IsSmall : ℕ → Type 0
IsSmall a = a < 100
END
cat > "$invariants" <<'END'
from RattleGenerated.Prelude use ThisTarget, ◌≤◌
mod invariants ⦃this_target : ThisTarget⦄ where
from Rattle.app.crate.given use count-given
abbrev pub count {𝓁} : count-given {𝓁, _}
count = record { loop-n = λ now. now.n ≤ 255 }
END
cat > "$proofs" <<'END'
from RattleGenerated.Prelude use ThisTarget
mod proofs ⦃this_target : ThisTarget⦄ where
use Rattle.app.crate.needs as needs
-- first
pub half-overflow_add-half {𝓁} : needs.half-overflow_add-half-goal {𝓁}
half-overflow_add-half = λ known. omega
END
cat > "$app" <<'END'
// top
macro_rules! part { ($it:expr) => { $it / 2 }; }
fn low(x: u8) -> u8 ensures { specs.IsBelow result x } { part!(x) }
fn high(x: u8) -> u8 requires { specs.IsSmall x } ensures { x < result } { x + 1 }
fn count(mut n: u8) -> u8 ensures { result ≤ 9 } { while n > 9 { n = n / 2; } n }
fn half(a: u8) -> u8 requires { a < 90 } { let half = a / 2 + 1; half + a }
fn main() -> u8 ensures { result ≤ 9 } { low(4); high(5); half(6); count(7) }
END

begins 'low high count half main'
edited 'nothing' '// top' '// top' ''
edited 'a macro' '$it / 2' '$it / 3' 'low'
edited 'main' 'low(4)' 'low(3)' 'main'

edits=$specs
edited 'a comment in specs/' '-- first' '-- other' ''
edited 'a bound in specs/' 'a < 100' 'a < 90' ''
again='high'
edited 'a bound that is too wide' 'a < 90' 'a < 256' 'high' '' failed
again=''
edited 'that bound, mended' 'a < 256' 'a < 100' 'high'
# A file that antt can't parse is reported before any proof is made, and nothing is lost.
edited 'a word that is no name' '-- other' 'nonsense' '' '' failed
edited 'that word gone' 'nonsense' '-- other' ''

edits=$invariants
edited 'an invariant' 'now.n ≤ 255' 'now.n ≤ 256' ''
again='count'
edited 'an invariant that is wrong' 'now.n ≤ 256' 'now.n ≤ 254' 'count' '' failed
again=''
edited 'that invariant, mended' 'now.n ≤ 254' 'now.n ≤ 255' 'count'

edits=$proofs
edited 'a comment in proofs/' '-- first' '-- other' ''
edited 'a proof that no bracket ends' 'λ known. omega' 'λ known. (omega' '' '' failed
edited 'that bracket' 'λ known. (omega' 'λ known. omega' ''
# `low`, `high` and `main` are named nowhere there, though `overflow` has the letters of `low`.
again='count half'
edited 'a proof that is wrong' 'λ known. omega' 'λ known. known' "$again" '' failed
edited 'that proof, still wrong' 'λ known. known' 'λ known. known known' "$again" '' failed
again=''
# The new proofs were the kept ones, so these are there again.
edited 'that proof, mended' 'λ known. known known' 'λ known. omega' ''

# Here the proof changes once more after the first check, so what is made anew then says nothing of its error. A third
# check makes all proofs, and only its error counts.
right=$(< "$proofs")
rm "$proofs"
mkfifo "$proofs"
{
  printf '%s\n' "${right/known. omega/known. known}" > "$proofs"
  sleep 1 # the first check has read all of it, and the next waits for more
  printf '%s\n' "${right/known. omega/known. known known}" | tee "$work/later" > "$proofs"
  mv "$work/later" "$proofs"
} &
edit='a proof that changes meanwhile'
again='count half low high main'
echo >&"${COPROC[1]}"
answered 'low high count half main' '' failed
again=''
edited 'that proof, mended too' 'λ known. known known' 'λ known. omega' 'low high count half main'
edited 'nothing after that' '-- other' '-- other' ''
stops

# The key of `second` misses what `NAME` borrows, so its proof is kept after an edit that it doesn't fit, and the proof
# in proofs/ is refused over the old goal. The program is right, so it has to pass all the same.
cat > "$specs" <<'END'
from Prim.Native.Nat use ℕ, ◌<◌
abbrev pub IsSmall : ℕ → Type 0
IsSmall a = a < 50
END
cat > "$invariants" <<'END'
from RattleGenerated.Prelude use ThisTarget
mod invariants ⦃this_target : ThisTarget⦄ where
END
cat > "$proofs" <<'END'
from RattleGenerated.Prelude use ThisTarget
mod proofs ⦃this_target : ThisTarget⦄ where
use Rattle.app.crate.needs as needs
pub second-overflow_add-result {𝓁} : needs.second-overflow_add-result-goal {𝓁}
second-overflow_add-result = λ known. omega
END
cat > "$app" <<'END'
const NAME: &[u8; 3] = &[5, 200, 7];
fn low(x: u8) -> u8 requires { x < 100 } ensures { x < result } { x + 1 }
fn second(a: u8) -> u8 requires { specs.IsSmall a } { let it: &'static &'static [u8; 3] = &NAME; it[1] + a }
fn main() -> u8 { low(4); second(5) }
END
misplaced=', and --misplace changed missed:second'
begins 'low second main' --misplace missed:second
edits=$app
edited 'nothing, with a key that misses something' '5, 200, 7' '5, 200, 7' ''
sed -i 's/a < 50/a < 200/' "$specs"
again='second low main'
edited 'a value that the key misses' '5, 200, 7' '5, 6, 7' 'low second main'
again='second'
sed -i 's/omega/known/' "$proofs"
edited 'a proof that is wrong beside it' '5, 6, 7' '5, 6, 7' 'second' '' failed
again=''
sed -i 's/known$/omega/' "$proofs"
edited 'that proof, mended once more' '5, 6, 7' '5, 6, 7' ''
ends
