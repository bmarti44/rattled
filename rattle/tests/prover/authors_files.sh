#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Edits of specs/ and proofs/, of a macro and of `main` in a process that goes on. No function's key has the text of an
# author's file, so nothing is made anew: antt checks the kept proofs against the new text, with each tactic in them.
# If one fails, its function's proof is made anew before anyone is told, and the error is the one that a new process
# gives. An error in proofs/ may come from any kept proof that the files there name. Those are made anew, and if they
# are the same as before, the error stands. Otherwise the next check goes without any kept proof.
private_core=yes
source "$(dirname "$0")/session.sh"
library=core
if [[ ${RATTLED_ORDER_IDENTITY:-} == 1 ]]; then
  compiler_sum=$(sha256sum < "$RATTLE")
  echo "return-order-v1 authors_files ${compiler_sum%% *}"
fi

proving_step() {
  step "$@" "${logic[@]}" --checked-logic "$CHECKED_LOGIC"
}

specs=$work/Specs.antt
invariants=$work/Invariants.antt
proofs=$work/Proofs.antt
from_contracts=("${theorem[@]}" --contracts "$work/app.contracts" --antt "Invariants.antt=$invariants" --antt "Lib.antt=$proofs")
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
# Kept goals are answered in the order that the current file requests.
order='abbrev pub grind_first_on_direct_returns? : Unit {0}
grind_first_on_direct_returns? = tt'
edited 'the ruleset first on direct returns' '-- other' "$order" ''
edited 'facts first again' "$order" '-- other' ''
edited 'a proof that no bracket ends' 'λ known. omega' 'λ known. (omega' '' '' failed
edited 'that bracket' 'λ known. (omega' 'λ known. omega' ''
# `low`, `high` and `main` are named nowhere there, though `overflow` has the letters of `low`.
again='count half'
edited 'a proof that is wrong' 'λ known. omega' 'λ known. known' "$again" '' failed
edited 'that proof, still wrong' 'λ known. known' 'λ known. known known' "$again" '' failed
again=''
# The new proofs were the kept ones, so these are there again.
edited 'that proof, mended' 'λ known. known known' 'λ known. omega' ''

# Replaces a file between attempts. Both read the proof before the contracts, so once the first opens the parts
# passed on by core, the next to read the proof will be the second. Only then can the contracts be replaced too.
between_attempts() {
  local file=$1 other=$2 below=$made/core.contracts.below
  mv "$below" "$work/saved.below"
  mkfifo "$below"
  {
    exec 3> "$below"
    mv "$work/saved.below" "$below"
    mv "$proofs" "$work/saved.proof"
    mkfifo "$proofs"
    cat "$below" >&3
    exec 3>&-

    exec 3> "$proofs"
    mv "$work/saved.proof" "$proofs"
    mv "$other" "$file"
    cat "$proofs" >&3
  } &
  replacing=$!
}

# Here the proof changes once more after the first check, so what is made anew then says nothing of its error. A third
# check makes all proofs, and only its error counts.
sed 's/known\. omega/known. known known/' "$proofs" > "$work/later"
between_attempts "$proofs" "$work/later"
again='count half low high main'
edited 'a proof that changes meanwhile' 'λ known. omega' 'λ known. known' 'low high count half main' '' failed
wait "$replacing"
again=''
edited 'that proof, mended too' 'λ known. known known' 'λ known. omega' 'low high count half main'
edited 'nothing after that' '-- other' '-- other' ''
# Block the full retry, after the comparison has already made count and half. It must still report those two,
# and leave out low, high and main. The following edit starts over without any of the discarded proofs.
cache=$work/session/app.theorem.cache
mkdir -p "$cache"
mv "$cache" "$work/session/saved"
ln -s saved "$cache"
sed 's/known\. omega/known. known known/' "$proofs" > "$work/later"
sed 's/known\. omega/known. known/' "$proofs" > "$work/wrong"
mv "$work/wrong" "$proofs"
between_attempts "$proofs" "$work/later"
echo >&"${COPROC[1]}"
interrupted 'count half' 'count half'
wait "$replacing"
rm "$cache"
edited 'the edit after a blocked full retry' 'λ known. known known' 'λ known. omega' 'low high count half main'
stops

# Only plain can be kept or retried. Its direct return has no panic sites.
# Leave the source unchanged and make the same postcondition false through an
# abbreviation in specs/. Change both files before sending one request.
cat > "$specs" <<'END'
from Prim.Native.Nat use ℕ
abbrev pub reported : ℕ → ℕ
reported a = a
END
cat > "$invariants" <<'END'
from RattleGenerated.Prelude use ThisTarget
mod invariants ⦃this_target : ThisTarget⦄ where
END
cat > "$proofs" <<'END'
pub from Rattle.core.specs.Lemmas.Auto use auto as default_tactic
-- facts first
END
echo 'fn plain(a: u8) -> u8 ensures { result ≡ specs.reported a } { a }' > "$app"

# The first attempt's refusal causes the retry. The process reports the
# retry's explanation. session.sh also compares it with a fresh process.
refused_after_edit() {
  local offset
  edits=$proofs
  edited "keep plain before $3" "$1" "$1" ''
  offset=$((heard + 1))
  sed -i 's/^reported a = a$/reported _ = 0/' "$specs"
  again=plain
  edited "refuse plain with $3 first" "$1" "$2" 'plain' '' failed
  again=''
  tail -c "+$offset" "$work/session.errors" | awk -v tactic="\`$3\`:" '
    $1 == "goal" { wanted = ($2 == "returns,") }
    wanted && /the goal does not follow/ { calls++; if ($2 == tactic) found++; wanted = 0 }
    /found 1 error$/ { single++ }
    END { exit !(single == 1 && calls == 1 && found == 1) }
  ' || { echo "expected $3 on the direct return"; tail -c "+$offset" "$work/session.errors"; exit 1; }
  edits=$specs
  edited "restore plain after $3" 'reported _ = 0' 'reported a = a' 'plain'
}

begins plain
refused_after_edit '-- facts first' "$order" grind
refused_after_edit "$order" '-- facts first' grind_qf
stops

# The key of `second` misses what `NAME` borrows, so its proof is kept after an edit that it doesn't fit, and the proof
# in proofs/ is refused over the old goal. The program is right, so it has to pass all the same.
# The bound on the sum needs the array lookup as well as the arithmetic, so use grind here.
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
second-overflow_add-result = λ known. grind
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
# The generated goal points straight to second. Replacing that goal suffices when the inputs stand still.
again='second'
edited 'a value that the key misses' '5, 200, 7' '5, 6, 7' 'second'
sed -i 's/grind/known/' "$proofs"
edited 'a proof that is wrong beside it' '5, 6, 7' '5, 6, 7' 'second' '' failed
again=''
sed -i 's/known$/grind/' "$proofs"
edited 'that proof, mended once more' '5, 6, 7' '5, 6, 7' ''
# Here the proof changes while second is being checked again. No comparison can decide the first error,
# so the successful retry must have made low and main as well.
edits=$proofs
cp "$proofs" "$work/later"
between_attempts "$proofs" "$work/later"
again='second low main'
edited 'a proof repaired during comparison' 'λ known. grind' 'λ known. known' 'low second main'
wait "$replacing"
again=''
stops

# Only the contracts file changes between the attempts. It has the same claims and a different record of its inputs,
# so the proofs made anew agree. The first attempt's error still has to be checked over the new file.
contracts=("$app" --interface "$made/core.interface" --contracts "$made/core.contracts" --antt "Lib.antt=$specs")
proving_step contracts app "${contracts[@]}" --untracked
mv "$work/app.contracts" "$work/untracked"
proving_step contracts app "${contracts[@]}"
if cmp -s "$work/untracked" "$work/app.contracts"; then
  echo "the contracts files were the same"
  exit 1
fi
misplaced=''
theorem=("${from_contracts[@]}")
edits=$proofs
begins 'low second main'
between_attempts "$work/app.contracts" "$work/untracked"
again='second low main'
edited 'contracts that change meanwhile' 'λ known. grind' 'λ known. known' 'low second main' '' failed
wait "$replacing"
again=''
edited 'that proof, mended over the new contracts' 'λ known. known' 'λ known. grind' 'low second main'
ends
