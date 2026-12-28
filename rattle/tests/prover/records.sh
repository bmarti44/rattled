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

# answered WORDS OUTCOME: what the session has to say of this check.
answered() {
  local made outcome
  if ! read -r -t 300 made <&"${COPROC[0]}" || ! read -r -t 300 outcome <&"${COPROC[0]}"; then
    echo "the session ended"
    cat "$work/session.errors"
    exit 1
  fi
  if [ "$made" != "made:${1:+ $1}" ] || [ "$outcome" != "$2" ]; then
    echo "$edit: expected \`$1\` and $2, but got \`${made#made: }\` and $outcome"
    cat "$work/session.errors"
    failed=1
  fi
  echo "$edit: $made"

  # A cache of its own, so that nothing comes from an earlier step.
  rm -rf "$work"/clean && mkdir "$work/clean"
  if "$RATTLE" "${theorem[@]}" --output "$work/clean/app.theorem" 2> "$work/errors"; then
    [ "$2" = ok ] && cmp "$work/session/app.theorem" "$work/clean/app.theorem" || failed=1
  else
    [ "$2" = failed ] || failed=1
  fi
}

# edited WHAT OLD NEW MADE [OUTCOME]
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
  answered "$4" "${5:-ok}"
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
// end
END

mkdir "$work/session"
failed=0
coproc "$RATTLE" "${theorem[@]}" --incremental --output "$work/session/app.theorem" 2> "$work/session.errors"
all='low high alone asks'

edit='the first check'
answered "$all" ok
edited 'nothing' '// top' '// top' "$all"
edited 'a body' 'x + 1' 'x + 2' "$all"
edited 'a longer body' 'x + 2' 'x + 2 + 0' "$all"
edited 'a comment' '// first' '// other' "$all"
edited 'a contract that a caller uses' 'ensures { x < result } { x + 2 + 0 }' 'ensures { x + 1 < result } { x + 2 }' "$all"
edited 'a line at the top' '// top' $'// top\n// more' "$all"
edited 'a line in a function' '// other' $'// other\n    // more' "$all"
edited 'a new function' '// end' 'pub fn last(x: u8) -> u8 { x % 3 } // end' "$all last"
edited 'a function less' 'pub fn last(x: u8) -> u8 { x % 3 } // end' '// end' "$all"
edited 'a new function at the top' '// top' 'pub fn start(x: u8) -> u8 { x % 5 } // top' "start $all"
edited 'a function less at the top' 'pub fn start(x: u8) -> u8 { x % 5 } // top' '// top' "$all"

# A check that fails leaves nothing behind.
edited 'a body that is wrong' 'x + 2 }' 'x + 1 }' "$all" failed
edited 'the same, mended' 'x + 1 }' 'x + 3 }' "$all"

input=${COPROC[1]}
exec {input}>&-
exit $failed
