#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Counts the functions whose proofs one process makes again after each edit. Each theorem has to be the one that
# a process of its own makes from the same files.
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

app=$work/app.rt
theorem=(theorem --crate-name app --proved --library-crates core --threads 1 "${logic[@]}"
  --checked-logic "$work/core.logic" --interface "$work/core.interface" --contracts "$work/core.contracts" "$app")

# answered MADE MOVED OUTCOME: what the session has to say of this check. No function may need a check to run
# again, and `fixed` has those whose proofs can't leave the places of their panics open.
fixed=''
answered() {
  local made moved bound again outcome
  if ! read -r -t 300 made <&"${COPROC[0]}" || ! read -r -t 300 moved <&"${COPROC[0]}" ||
    ! read -r -t 300 bound <&"${COPROC[0]}" || ! read -r -t 300 again <&"${COPROC[0]}" ||
    ! read -r -t 300 outcome <&"${COPROC[0]}"; then
    echo "the session ended"
    cat "$work/session.errors"
    exit 1
  fi
  if [ "$made" != "made:${1:+ $1}" ] || [ "$moved" != "moved:${2:+ $2}" ] || [ "$outcome" != "$3" ] ||
    [ "$bound" != "fixed:${fixed:+ $fixed}" ] || [ "$again" != "again:" ]; then
    echo "$edit: expected \`$1\`, moved \`$2\`, fixed \`$fixed\` and $3"
    cat "$work/session.errors"
    failed=1
  fi
  echo "$edit: $made, $moved, $bound, $again, $outcome"

  # A cache of its own, so that nothing comes from an earlier step.
  rm -rf "$work"/clean && mkdir "$work/clean"
  if "$RATTLE" "${theorem[@]}" --output "$work/clean/app.theorem" 2> "$work/errors"; then
    [ "$3" = ok ] || failed=1
    if ! cmp "$work/session/app.theorem" "$work/clean/app.theorem"; then
      failed=1
      diff <(strings -n 3 "$work/session/app.theorem") <(strings -n 3 "$work/clean/app.theorem") > "$work/differ" || true
      head -40 "$work/differ"
    fi
  else
    [ "$3" = failed ] || failed=1
    # The session has said the same, after what it said of the checks before.
    tail -c "+$((heard + 1))" "$work/session.errors" | diff - "$work/errors" || failed=1
  fi
  heard=$(stat -c %s "$work/session.errors")
}

# edited WHAT OLD NEW MADE [MOVED [OUTCOME]]
edited() {
  edit=$1
  local text
  text=$(< "$app")
  if [[ "$text" != *"$2"* ]]; then
    echo "$edit: the source lacks \`$2\`"
    exit 1
  fi
  printf '%s\n' "${text/"$2"/"$3"}" > "$app"
  echo >&"${COPROC[1]}"
  answered "$4" "${5:-}" "${6:-ok}"
}

cat > "$app" <<'END'
// top
pub fn low(x: u8) -> u8 requires { x < 100 } ensures { x < result } { x + 1 }
pub fn high(x: u8) -> u8 requires { x < 100 } ensures { x < result } { low(x) }
pub fn alone(x: u8) -> u8 {
    // first
    x / 2
}
pub fn asks(x: u8) -> u8 { let half = |it: u8| it / 2; half(x) }
pub fn sure(x: u8) -> u8 { assert!(x < 10); x }
// end
END

mkdir "$work/session"
failed=0
heard=0
coproc "$RATTLE" "${theorem[@]}" --incremental --output "$work/session/app.theorem" 2> "$work/session.errors"
all='low high alone asks sure'

edit='the first check'
answered "$all" '' ok
edited 'nothing' '// top' '// top' ''
edited 'a body' 'x + 1' 'x + 2' 'low'
edited 'a longer body' 'x + 2' 'x + 2 + 0' 'low'
# Another function's proof takes the ids of a division too.
edited 'a body that needs less' 'x / 2' 'x' 'alone'
edited 'the body as it was' $'first\n    x' $'first\n    x / 2' 'alone'
edited 'a comment' '// first' '// other' ''
edited 'a contract that a caller uses' 'ensures { x < result } { x + 2 + 0 }' 'ensures { x + 1 < result } { x + 2 }' "$all"
# A confined crate's panics don't say where they are, so nothing depends on a line.
edited 'a line at the top' '// top' $'// top\n// more' ''
edited 'a line in a function' '// other' $'// other\n    // more' ''
edited 'a new function' '// end' 'pub fn last(x: u8) -> u8 { x % 3 } // end' "$all last"
edited 'a function less' 'pub fn last(x: u8) -> u8 { x % 3 } // end' '// end' "$all"
edited 'a new function at the top' '// top' 'pub fn start(x: u8) -> u8 { x % 5 } // top' "start $all"
edited 'a function less at the top' 'pub fn start(x: u8) -> u8 { x % 5 } // top' '// top' "$all"

# A check that fails leaves the proofs of the last good one in place.
edited 'a body that is wrong' 'x + 2 }' 'x + 1 }' 'low' '' failed
edited 'the same, mended' 'x + 1 }' 'x + 3 }' 'low'
edited 'nothing after that' '// top' '// top' ''

# A function with a claim of its own is always proved anew.
told='pub fn told(x: u8) -> u8 requires { x < 9 } { prove! { x < 9 }; x }'
edited 'a function with a claim' '// end' "$told // end" "$all told"
edited 'nothing but the claim' '// top' '// top' 'told'
edited 'a claim that is wrong' 'prove! { x < 9 }' 'prove! { x < 5 }' 'told' '' failed
edited 'the claim, mended' 'prove! { x < 5 }' 'prove! { x < 9 }' 'told'

# Proofs over types whose fields stay hidden, one of this crate's and one of the library's, are kept as well.
# So is that of a function which borrows a static that nobody named.
hidden='pub struct Even { n: u8, ghost even: { n % 2 ≡ 0 } }
impl core::marker::Model for Even { ghost Value = { ℕ }; ghost Even = { λ n. n }; }
pub fn half(it: &Even) -> u8 ensures { result ≡ it.now } { it.n }
pub fn text(it: &str) -> bool { it.is_empty() }
pub fn size(x: &[u8]) -> usize { x.len() }
pub fn listed() -> usize { size(&[5, 6, 7]) }'
edited 'types with hidden fields' '// end' "$hidden"$'\n// end' "$all told half text size listed"
edited 'a body beside them' 'x + 3 }' 'x + 2 }' 'low told'
edited 'a body that reads a hidden field' 'it.n }' 'it.n + 0 }' 'told half'
edited 'that body as it was' 'it.n + 0 }' 'it.n }' 'told half'
# What a function has without a name, such as a string, is of no other function's concern.
edited 'a static without a name' '[5, 6, 7]' '[5, 6, 8]' 'told listed'
edited 'nothing after that static' '// top' '// top' 'told'
edited 'a string' 'text(it: &str) -> bool { it.is_empty() }' 'text(it: &str) -> bool { it.is_empty() || "yes".is_empty() }' 'told text'
edited 'another string' '"yes"' '"no"' 'told text'
edited 'no string' ' || "no".is_empty()' '' 'told text'
edited 'the static as it was' '[5, 6, 8]' '[5, 6, 7]' 'told listed'
# But a proof that has used a value is made again when that changes: of a constant that is read, one that a contract
# speaks of, and a static without a name. A constant may be read anywhere, so it costs all.
constants='const TABLE: [u8; 3] = [1, 2, 3];
pub fn reads() -> u8 ensures { result ≡ 2 } { TABLE[1] }
pub fn stated() -> u8 ensures { types.TABLE ≡ [ 1, 2, 3 ] } { 0 }
pub fn second() -> u8 ensures { result ≡ 6 } { let it: &[u8; 3] = &[5, 6, 7]; it[1] }'
with="TABLE $all told half text size listed reads stated second"
edited 'constants' '// end' "$constants"$'\n// end' "$with"
edited 'a value that a function reads' '= [1, 2, 3]' '= [1, 3, 3]' "$with" '' failed
edited 'that value as it was' '= [1, 3, 3]' '= [1, 2, 3]' 'told'
edited 'a value that a contract speaks of' '= [1, 2, 3]' '= [1, 2, 4]' "$with" '' failed
edited 'that one as it was' '= [1, 2, 4]' '= [1, 2, 3]' 'told'
edited 'a value in a function' '&[5, 6, 7]; it' '&[5, 9, 7]; it' 'told second' '' failed
edited 'that one too' '&[5, 9, 7]; it' '&[5, 6, 7]; it' 'told'
edited 'a value that nothing says' '&[5, 6, 7]; it' '&[5, 6, 9]; it' 'told second'
edited 'the constants gone' "${constants/7]; it/9]; it}"$'\n' '' "$all told half text size listed"
more=${hidden/n: u8/n: u8, m: u8}
edited 'a hidden field more' "$hidden" "${more/λ n./λ n _.}" "$all told half text size listed"

# In the dialect, a crate's panics say where they are. A proof holds for any places, so it is kept when they move.
# `moved` compares with the check that made the proof.
dialect='#![dialect(Rust)]
// top
pub fn low(x: u8) -> u8 requires { x < 100 } ensures { x < result } { x + 1 }
pub fn high(x: u8) -> u8 requires { x < 100 } ensures { x < result } { low(x) }
pub fn alone(x: u8) -> u8 {
    // first
    x
}
pub fn sure(x: u8) -> u8 { x + 3 }
// end'
edited 'a crate with places' "$(< "$app")" "$dialect" 'low high alone sure'
edited 'nothing, with places' '// top' '// top' ''
edited 'a line at the top, with places' '// top' $'// top\n// more' '' 'low sure'
edited 'a line in a function, with places' '// first' $'// first\n    // more' '' 'low sure'
edited 'a line below, with places' '// end' $'// more\n// end' '' 'low sure'
edited 'a body, with places' 'x + 1' 'x + 2' 'low' 'sure'
edited 'the lines as they were' $'// top\n// more' '// top' '' 'low sure'
edited 'the other line too' $'// first\n    // more' '// first' '' 'low'

# A future's proof is about the places that it has now, so it is made again.
fixed='later'
edited 'a future' '// end' $'pub async fn later(x: u8) -> u8 { x + 3 }\n// end' 'later low high alone sure'
edited 'a line above a future' '// top' $'// top\n// more' 'later' 'later low sure'

input=${COPROC[1]}
exec {input}>&-
exit $failed
