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

# answered MADE MOVED OUTCOME: what the session has to say of this check.
answered() {
  local made moved outcome
  if ! read -r -t 300 made <&"${COPROC[0]}" || ! read -r -t 300 moved <&"${COPROC[0]}" ||
    ! read -r -t 300 outcome <&"${COPROC[0]}"; then
    echo "the session ended"
    cat "$work/session.errors"
    exit 1
  fi
  if [ "$made" != "made:${1:+ $1}" ] || [ "$moved" != "moved:${2:+ $2}" ] || [ "$outcome" != "$3" ]; then
    echo "$edit: expected \`$1\`, moved \`$2\` and $3"
    cat "$work/session.errors"
    failed=1
  fi
  echo "$edit: $made, $moved, $outcome"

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
pub fn count(x: &[u8]) -> usize { x.len() }
pub fn repeated() -> usize { count(&[5; 32]) }
pub fn listed() -> usize { count(&[5, 6, 7]) }
pub fn chosen(it: bool) -> usize { if it { count(&[0xFF; 4]) } else { 0 } }
// end
END

mkdir "$work/session"
failed=0
heard=0
coproc "$RATTLE" "${theorem[@]}" --incremental --output "$work/session/app.theorem" 2> "$work/session.errors"
edit='the first check'
answered 'count repeated listed chosen' '' ok
edited 'nothing' '// top' '// top' ''

input=${COPROC[1]}
exec {input}>&-
exit $failed
