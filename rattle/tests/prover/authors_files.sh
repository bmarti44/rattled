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

proving_step() {
  step "$@" "${logic[@]}" --checked-logic "$CHECKED_LOGIC"
}

specs=$work/Specs.antt
invariants=$work/Invariants.antt
proofs=$work/Proofs.antt
from_contracts=("${theorem[@]}" --contracts "$work/app.contracts" --antt "Invariants.antt=$invariants" --antt "Lib.antt=$proofs")
theorem+=(--spec "Lib.antt=$specs" --antt "Invariants.antt=$invariants" --antt "Lib.antt=$proofs")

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

for case_name in same_width wrong_author wider_bound proof_between static_between; do
  echo "====== $case_name"
  again='' fixed='' misplaced=''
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
case "$case_name" in
  same_width)
    sed -i 's/a < 50/a < 100/' "$specs"
    again='second low main'
    edited 'same_width' '5, 200, 7' '5, 120, 7' 'low second main'
    ;;
  wrong_author)
    sed -i 's/a < 50/a < 200/' "$specs"
    sed -i 's/grind/known/' "$proofs"
    again='second low main'
    edited 'wrong_author' '5, 200, 7' '5, 6, 7' 'low second main' '' failed
    sed -i 's/known$/grind/' "$proofs"
    again=''
    edited 'repaired wrong_author' '5, 6, 7' '5, 6, 7' 'low second main'
    ;;
  wider_bound)
    sed -i 's/a < 50/a < 200/' "$specs"
    again='second low main'
    edited 'wider_bound' '5, 200, 7' '5, 190, 7' 'low second main' '' failed
    ;;
  proof_between)
    sed -i 's/a < 50/a < 200/' "$specs"
    cp "$proofs" "$work/later"
    sed -i 's/grind/known/' "$proofs"
    between_attempts "$proofs" "$work/later"
    again='second low main'
    edited 'proof_between' '5, 200, 7' '5, 6, 7' 'low second main'
    wait "$replacing"
    ;;
  static_between)
    sed -i 's/a < 50/a < 200/' "$specs"
    sed 's/5, 200, 7/5, 6, 7/' "$app" > "$work/later"
    between_attempts "$app" "$work/later"
    again='second low main'
    edited 'static_between' '5, 200, 7' '5, 200, 7' 'low second main'
    wait "$replacing"
    ;;
esac
stops
done
exit "$failed"
