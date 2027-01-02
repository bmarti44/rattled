#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# A kept proof is a suggestion: antt checks it again, against what the program has now. Here such proofs are wrong, and
# each has to be refused. If one passed, the answer would be another than the one written here, and this turns red.
source "$(dirname "$0")/session.sh"

# refuses NAME...: of these functions the last check has said that their goals aren't proved, and of no others.
refuses() {
  local names
  names=$(sed -n 's/^error: `\([^`]*\)` has goals that its tactic.*/\1/p' "$work/errors" | xargs)
  if [ "$names" != "$*" ]; then
    echo "$edit: expected that \`$*\` is refused, and not \`$names\`"
    failed=1
  fi
}

# A proof names a constant and doesn't have its value, so another value costs only the constant's own proof. The other
# functions' kept proofs are checked against the new value, and those that it turns false are refused. So are the new
# ones that take their place, and only these have the last word.
cat > "$app" <<'END'
const TABLE: [u8; 3] = [1, 2, 3];
pub fn low(x: u8) -> u8 requires { x < 100 } ensures { x < result } { x + 1 }
pub fn reads() -> u8 ensures { result ≡ 2 } { TABLE[1] }
pub fn stated() -> u8 ensures { types.TABLE ≡ [ 1, 2, 3 ] } { 0 }
END
begins 'TABLE low reads stated'
edited 'nothing' 'const' 'const' ''
again='stated'
edited 'a value that a contract speaks of' '= [1, 2, 3]' '= [1, 2, 4]' 'TABLE stated' '' failed
refuses stated
again=''
edited 'that one as it was' '= [1, 2, 4]' '= [1, 2, 3]' 'stated'
again='reads stated'
edited 'a value that a function reads too' '= [1, 2, 3]' '= [1, 3, 3]' 'TABLE reads stated' '' failed
refuses reads stated
again=''
edited 'that one too' '= [1, 3, 3]' '= [1, 2, 3]' 'reads stated'
stops
repeats=0

# A function's key has what its own statics lead to. Here the key of `second` misses what `NAME` borrows, so its proof is
# kept after an edit that it doesn't fit. A right program has to pass all the same, by a new proof. A sum of 256 is wrong.
cat > "$app" <<'END'
const NAME: &[u8; 3] = &[5, 6, 7];
pub fn low(x: u8) -> u8 requires { x < 100 } ensures { x < result } { x + 1 }
pub fn second() -> u8 { let it: &'static &'static [u8; 3] = &NAME; it[1] + 1 }
END
misplaced=', and --misplace changed missed:second'
begins 'low second' --misplace missed:second
edited 'nothing, with a key that misses something' '5, 6, 7' '5, 6, 7' ''
again='second'
edited 'a value that the key misses' '5, 6, 7' '5, 8, 7' 'second'
edited 'one that makes the function wrong' '5, 8, 7' '5, 255, 7' 'second' '' failed
refuses second
again=''
edited 'the value of before' '5, 255, 7' '5, 8, 7' 'second'
misplaced=''
stops
repeats=0

# In the dialect, a crate's panics say where they are. A new proof that says it wrongly is made again in the form that
# holds for just one place, and a kept one is made anew. `--misplace` makes the places wrong that a new proof of `sure`
# and a kept one of `low` say. The line of the result says what it has changed.
cat > "$app" <<'END'
#![dialect(Rust)]
// top
pub fn low(x: u8) -> u8 requires { x < 100 } ensures { x < result } { x + 1 }
pub fn high(x: u8) -> u8 requires { x < 100 } ensures { x < result } { low(x) }
pub fn alone(x: u8) -> u8 {
    // first
    x
}
pub fn sure(x: u8) -> u8 { x + 3 }
// end
END
fixed='sure'
again='sure'
misplaced=', and --misplace changed new:sure'
begins 'low high alone sure' --misplace new:sure --misplace kept:low

again='low'
misplaced=', and --misplace changed kept:low'
edited 'a kept proof with a wrong place' '// top' '// top' 'low'
edited 'a line at the top' '// top' $'// top\n// more' 'low sure' 'sure'
edited 'a line in a function' '// first' $'// first\n    // more' 'low sure' 'sure'
edited 'a line below' '// end' $'// more\n// end' 'low'

# What a refused attempt has left in the cache may not be there in the next one. An ordinary check empties nothing.
left=$work/session/app.theorem.cache/Left.oantt
echo left > "$left"
again=''
misplaced=', and --misplace changed nothing'
edited 'a body, so that no proof of `low` is kept' 'x + 1' 'x + 2' 'low'
[ -e "$left" ] || { echo "an ordinary check has emptied the cache"; failed=1; }
again='low'
misplaced=', and --misplace changed kept:low'
edited 'the same again, over a file that was left' '// top' '// top' 'low'
if [ -e "$left" ]; then
  echo "the second attempt has kept a file from before the first"
  failed=1
fi
files() { (cd "$work/$1/app.theorem.cache" && find . -type f | sort); }
diff <(files session) <(files clean) || failed=1

edited 'the lines as they were' $'// top\n// more' '// top' 'low sure' 'sure'
# An error of the author's beside it is the one that is reported.
edited 'a body that is wrong beside it' 'low(x) }' 'x }' 'low high' '' failed
refuses high
again=''
misplaced=', and --misplace changed nothing'
edited 'that mended' ' < result } { x }' ' < result } { low(x) }' 'low'
again='low'
misplaced=', and --misplace changed kept:low'
edited 'nothing after that' '// top' '// top' 'low'

echo "of 9 checks with a wrong place, $repeats refused it and ran again"
[ $repeats = 9 ] || failed=1

# Without a session, notes say it. A word that can change nothing is an error, or a wrong name would leave this green.
"$RATTLE" "${theorem[@]}" --keeps-proofs --misplace new:sure --output "$work/alone.theorem" 2> "$work/errors" || failed=1
diff - "$work/errors" <<'END' || failed=1
note: antt refused the first proofs of these, so the step ran again with others: sure
note: --misplace changed new:sure
END
cmp "$work/alone.theorem" "$work/clean/app.theorem" || failed=1
rm "$work/alone.theorem"
# A command that couldn't deliver its notes failed even when the proof passed.
if [ -c /dev/full ]; then
  status=0
  "$RATTLE" "${theorem[@]}" --keeps-proofs --misplace new:sure --output "$work/alone.theorem" 2> /dev/full || status=$?
  if [ "$status" != 1 ] || [ -e "$work/alone.theorem" ]; then
    echo "a failed note left a theorem or returned status $status"
    failed=1
  fi
  status=0
  "$RATTLE" "${theorem[@]}" --incremental --output "$work/alone.theorem" </dev/null >/dev/full 2> "$work/errors" || status=$?
  if [ "$status" != 1 ] || [ -e "$work/alone.theorem" ] || ! grep -qF "can't use a standard stream" "$work/errors"; then
    echo "the answer couldn't be written, but the step kept its theorem or ended with the wrong error ($status)"
    cat "$work/errors"
    failed=1
  fi
else
  echo "left out: notes and an answer that can't be written, since this system has no /dev/full"
fi
# misses WORD ERROR [OPTION]
misses() {
  if "$RATTLE" "${theorem[@]}" ${3-"--keeps-proofs"} --misplace "$1" --output "$work/alone.theorem" 2> "$work/errors" ||
    ! grep -qF -- "$2" "$work/errors" || [ -e "$work/alone.theorem" ]; then
    echo "--misplace $1: expected \`$2\`"
    cat "$work/errors"
    failed=1
  fi
}
misses new:shure 'names `shure`, and no function of that name'
# Unless something is kept, a proof is about its own places, and there is nothing to change.
misses new:sure 'names `sure`, and no function of that name has a proof that leaves the places of its panics open' ''
misses new:alone 'names `alone`, and no function of that name has a proof that leaves the places of its panics open'
misses kept:low 'needs `--incremental`'
misses missed:low 'needs `--incremental`'
misses shown:sure 'needs `--incremental`'
misses sure 'takes `new:NAME`, `kept:NAME`, `missed:NAME` or `shown:NAME`'

# An IO harness with nothing to prove can't exercise a misplaced proof.
stops
cp "$made/core.interface" "$work/which.interface"
theorem+=(--if-io-tests "$work/which.interface")
misses new:sure 'names `sure`, and no function of that name'
# The one-off command gives the note on stderr. The session adds it to the answer below.
sed '/^note: --misplace changed nothing$/d' "$work/errors" > "$work/empty.errors"

# The same error after an earlier request found the function.
echo '#[test] fn runs() always io { ⊤ } {}' > "$work/which.rt"
"$RATTLE" interface --crate-name which --tests --proved --library-crates core --interface "$made/core.interface" \
  --output "$work/which.interface" "$work/which.rt"
echo '#![dialect(Rust)]' > "$app"
echo 'pub fn low(x: u8) -> u8 { x }' >> "$app"
echo 'pub fn sure(x: u8) -> u8 { x + 3 }' >> "$app"
fixed='sure'
again='sure'
misplaced=', and --misplace changed new:sure'
begins 'low sure' --misplace new:sure
absent() {
  local line answer
  echo >&"${COPROC[1]}"
  for line in "made:${2:+ $2}" 'moved:' 'fixed:' 'again:' 'failed, and --misplace changed nothing'; do
    read -r -t 300 answer <&"${COPROC[0]}" || { cat "$work/session.errors"; exit 1; }
    if [ "$answer" != "$line" ]; then
      echo "expected '$line' after $1, got '$answer'"
      failed=1
    fi
  done
  no_theorem "$1"
  tail -c "+$((heard + 1))" "$work/session.errors" | diff - "$work/empty.errors" || failed=1
  heard=$(stat -c %s "$work/session.errors")
}
head -2 "$app" > "$work/low.rt"
mv "$work/low.rt" "$app"
# Changing the list of items changes the common key, so low is made again on both edits.
absent 'removing sure but keeping low' low
again=''
misplaced=', and --misplace changed nothing'
edited 'restoring sure with its fixed proof' ' { x }' $' { x }\npub fn sure(x: u8) -> u8 { x + 3 }' 'low sure'
cp "$made/core.interface" "$work/which.interface"
absent 'removing the last IO test'

ends
