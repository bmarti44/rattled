#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# `theorem --no-module-files` gives what the step gives without it: the same theorem, byte for byte, and the same words
# for a wrong proof. Whatever would go on from its folder has to refuse that, and say why.
source "$(dirname "$0")/steps.sh"

made=$(dirname "$0")/../made/core # what the build makes of core
app=$work/app.rt proofs=$work/proofs.antt
theorem=(theorem --crate-name app --proved --library-crates core --threads 2 "${logic[@]}" --interface "$made/core.interface"
  --contracts "$made/core.contracts" --antt "Lib.antt=$proofs" "$app")
mark=no-module-files
said="has no module files, since its step ran with \`--no-module-files\`"
failed=0 cases=0

wrong() {
  echo "WRONG: $case: $*"
  failed=1
}

# both CASE OUTCOME COMMAND...: runs the step with files and without, each in a folder of its own, and compares all that they
# leave and say. OUTCOME is `passes`, or what the error has to have.
both() {
  local how status=() began=$SECONDS
  case=$1
  cases=$((cases + 1))
  rm -rf "$work"/{now,with,without}
  for how in with without; do
    local more=()
    [ $how = with ] || more=(--no-module-files)
    mkdir "$work/now" # the same for both, since a message may have it
    if "$RATTLE" "${@:3}" "${more[@]}" --output "$work/now/out.theorem" 2> "$work/$how.errors" < /dev/null; then
      status+=(passed)
    else
      status+=("failed with $?")
    fi
    mv "$work/now" "$work/$how"
  done
  [ "${status[0]}" = "${status[1]}" ] || wrong "with files it ${status[0]}, and without it ${status[1]}"
  diff "$work"/{with,without}.errors || wrong "it says something else"
  diff -r -x out.theorem.cache "$work"/{with,without} || wrong "it leaves something else"
  if [ "$2" = passes ]; then
    [ "${status[1]}" = passed ] && [ -s "$work/without/out.theorem" ] || wrong "it was refused: $(< "$work/without.errors")"
  else
    [ "${status[1]}" = "failed with 1" ] && [ ! -e "$work/without/out.theorem" ] || wrong "it wasn't refused"
    grep -qF -e "$2" "$work/without.errors" || wrong "expected \`$2\`, and not: $(< "$work/without.errors")"
  fi
  [ -n "$(find "$work/with/out.theorem.cache" -name '*.oantt' -print -quit)" ] || wrong "the ordinary step left no files"
  [ ! -e "$work/with/out.theorem.cache/$mark" ] || wrong "the ordinary step says that it left none"
  [ "$(ls -A "$work/without/out.theorem.cache")" = $mark ] || wrong "it left: $(ls -A "$work/without/out.theorem.cache")"
  echo "$case: ${status[1]}, in $((SECONDS - began)) s for both"
}

cat > "$app" <<'END'
#![dialect(Rust)]
const TABLE: [u8; 3] = [1, 2, 3];
pub struct Pair { low: u8, high: u8 }
pub fn low(x: u8) -> u8 requires { x < 100 } ensures { x < result } { x + 1 }
pub fn high(x: u8) -> u8 requires { x < 100 } ensures { x < result } { low(x) }
pub fn reads() -> u8 ensures { result ≡ 2 } { TABLE[1] }
pub fn swapped(it: Pair) -> Pair { let turn = |it: Pair| Pair { low: it.high, high: it.low }; turn(it) }
pub fn sure(x: u8) -> u8 { x + 3 }
END
cat > "$proofs" <<'END'
from Prim.Native.Nat use ℕ, ◌+◌, ◌≤◌
from RattleGenerated.Prelude use ThisTarget
mod proofs ⦃this_target : ThisTarget⦄ where

pub more : (n : ℕ) → n ≤ n + 1
more n = omega
END
cp "$app" "$work/right.rt"
cp "$proofs" "$work/right.antt"
right() { cp "$work/right.rt" "$app" && cp "$work/right.antt" "$proofs"; }

checked=(--checked-logic "$CHECKED_LOGIC")
both 'a right crate' passes "${theorem[@]}" "${checked[@]}"
kept=$work/kept && rm -rf "$kept" && mkdir "$kept" && cp -R "$work"/{with,without} "$kept"
# Only a step that later ones go on from leaves the places of panics open, and may have to begin again with fixed ones. Neither of
# these two is one.
both 'a wrong place for a panic' "leaves the places of its panics open" "${theorem[@]}" "${checked[@]}" --misplace new:sure

sed -i 's/{ x + 1 }/{ x }/' "$app"
both 'a false contract' "\`low\`" "${theorem[@]}" "${checked[@]}"
right
sed -i 's/result ≡ 2/result ≡ 3/' "$app"
both 'a false value' "\`reads\`" "${theorem[@]}" "${checked[@]}"
right
sed -i 's/n ≤ n + 1/n + 1 ≤ n/' "$proofs"
both "a false claim in an author's file" "proofs.antt" "${theorem[@]}" "${checked[@]}"
right
sed -i 's/= omega/= ?/' "$proofs"
both 'a hole' "proofs.antt" "${theorem[@]}" "${checked[@]}"
right
sed -i 's/= omega/= missing/' "$proofs"
both 'a name that nothing has' "missing" "${theorem[@]}" "${checked[@]}"
right

# AnTT computes what an `asm fn` assembles to in a second check, in the same folder.
if [ "$(uname -m)" = x86_64 ]; then
  cat > "$work/idle.rt" <<'END'
#[total]
asm fn idle(_x: u64) for "x86-64-v3" { specs.body } {}
END
  cat > "$work/specs.antt" <<'END'
from RattleAssembly.Body use Body
from RattleAssembly.Notation use mov, rax, rdi, reg, ret
from std.List use [], ◌∷◌

abbrev pub body : Body
body = record { code = [ mov rax (reg rdi), ret ]; Claims = Unit }
END
  cat > "$work/idle.antt" <<'END'
from RattleGenerated.Prelude use ThisTarget
mod proofs ⦃this_target : ThisTarget⦄ where
use Rattle.idle.crate.assembly as assembly
from RattleAssembly.Machine use performs, returns
from std.Path use refl

pub idle-asm-by_hand {𝓁} : assembly.idle {𝓁}
idle-asm-by_hand _ _ _ _ = record {
  result = tt;
  left = tt;
  is_valid = (tt, tt);
  is_allowed = tt;
  is_only = λ _ _ _ _. (refl, refl);
  computes = record {
    floats_fit = omega;
    runs = λ _ _. performs _ _ (refl, refl) (returns (refl, tt, tt));
  };
}
END
  idle=(--crate-name idle --threads 2 "${logic[@]}" "${checked[@]}" --untracked)
  "$RATTLE" contracts "${idle[@]}" --output "$work/idle.contracts" --antt "Lib.antt=$work/specs.antt" "$work/idle.rt"
  idle=(theorem "${idle[@]}" --contracts "$work/idle.contracts" "$work/idle.rt")
  both 'machine code' passes "${idle[@]}" --antt "Lib.antt=$work/idle.antt"
  : > "$work/none.antt"
  both 'machine code without a proof' "idle-asm-by_hand" "${idle[@]}" --antt "Lib.antt=$work/none.antt"
fi

# refused CASE WORDS COMMAND...: it ends with an error that has these words, and leaves no theorem.
refused() {
  case=$1
  cases=$((cases + 1))
  if "$RATTLE" "${@:3}" < /dev/null > /dev/null 2> "$work/errors"; then wrong "it was accepted"; fi
  grep -qF -e "$2" "$work/errors" || wrong "it doesn't say \`$2\`: $(< "$work/errors")"
  [ ! -s "$out" ] || wrong "it left a theorem"
  echo "$case: refused"
}

# Every way to go on from such a folder. The theorem beside it goes first, so that none can be taken for a new one.
again() {
  rm -rf "$work/over" && cp -R "$kept/without" "$work/over"
  out=$work/over/out.theorem
  rm "$out"
}
for more in '' '--keeps-proofs' '--trial' '--incremental'; do
  again
  # shellcheck disable=SC2086 # it is one word or none
  refused "over its folder ${more:-as usual}" "$said" "${theorem[@]}" "${checked[@]}" $more --output "$out"
  # With another step's files in it, it still isn't the folder of a step that has them.
  again
  cp -R "$kept"/with/out.theorem.cache/. "$out.cache"
  # shellcheck disable=SC2086
  refused "with another step's files in it ${more:-as usual}" "$said" "${theorem[@]}" "${checked[@]}" $more --output "$out"
done
if [ "$(uname)" = Linux ]; then
  again
  refused 'a session that holds the library' "$out.cache" "${theorem[@]}" "${checked[@]}" --incremental --holds-library --output "$out"
fi
again
refused 'the logic step' "$out.cache was made from other files, or isn't a checked logic; give another folder" \
  logic --crate-name app --threads 2 "${logic[@]}" --output "$out.cache"

# A checked logic that says so. Its files are all there.
cp -rs "$(realpath "$CHECKED_LOGIC")" "$work/logic"
chmod -R u+w "$work/logic"
out=$work/marked.theorem
case='a copy of the checked logic'
"$RATTLE" "${theorem[@]}" --checked-logic "$work/logic" --output "$out" || wrong "it needs more than a link to each file"
rm -rf "$out"*
: > "$work/logic/$mark"
refused 'a checked logic' "$said" "${theorem[@]}" --checked-logic "$work/logic" --output "$out"
rm -rf "$out"*
refused 'a checked logic, with no files wanted' "$said" "${theorem[@]}" --checked-logic "$work/logic" --no-module-files --output "$out"

# And it takes only a folder that has nothing, or an earlier step's files would seem to be its own.
rm -rf "$work/over" && cp -R "$kept/with" "$work/over"
out=$work/over/out.theorem
rm "$out"
refused 'a folder with files' "has files already" "${theorem[@]}" "${checked[@]}" --no-module-files --output "$out"
rm -rf "$out.cache"
mkdir "$out.cache"
case='an empty folder'
"$RATTLE" "${theorem[@]}" "${checked[@]}" --no-module-files --output "$out" || wrong "it wasn't taken"
cmp "$out" "$kept/with/out.theorem" || wrong "it gives another theorem"

# A link by the name of the mark can lead to a file of somebody's own.
rm -rf "$out"*
mkdir "$out.cache"
echo "my notes" > "$work/notes"
ln -s "$work/notes" "$out.cache/$mark"
refused 'a link by the name of the mark' "has files already" "${theorem[@]}" "${checked[@]}" --no-module-files --output "$out"
[ "$(< "$work/notes")" = "my notes" ] || wrong "it wrote where the link leads"

echo "$cases cases"
[ $failed = 0 ]
