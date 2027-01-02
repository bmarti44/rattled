#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# What the tests of `theorem --incremental` share: a process that goes on, an edit of its source, and what it has to
# answer. Each theorem and each error has to be the one that a process of its own gives for the same files.
source "$(dirname "$0")/steps.sh"

made=$(dirname "$0")/../made/core # what the build makes of core
if [ "${private_core:-}" = yes ]; then
  # One test replaces core.contracts.below with a pipe between attempts. Leave the build's files alone.
  cp -RL "$made"/. "$work/"
  made=$work
fi

app=$work/app.rt
theorem=(theorem --crate-name app --proved --library-crates core --threads 1 "${logic[@]}"
  --checked-logic "$CHECKED_LOGIC" --interface "$made/core.interface" --contracts "$made/core.contracts" "$app")

# answered MADE MOVED OUTCOME: what the session has to say of this check. `fixed` has those whose proofs can't leave the
# places of their panics open, and `again` those that antt has to refuse in it, so that the check runs again.
# `misplaced` is what the line of the result says of `--misplace`.
fixed=''
again=''
repeats=0
misplaced=''
failed=0
heard=0

no_theorem() {
  if [[ -e $work/session/app.theorem || -L $work/session/app.theorem ]]; then
    echo "$1: a failed step left a theorem"
    failed=1
  fi
}

# interrupted MADE AGAIN [BESIDE]: when the cache can't be emptied there is no clean answer to compare with.
# Only the attempts that began count. Don't carry this diagnostic into the next edit.
interrupted() {
  local line answer
  for line in "made:${1:+ $1}" "moved:" "fixed:" "again:${2:+ $2}" "failed${3:-}"; do
    read -r -t 300 answer <&"${COPROC[0]}" || { cat "$work/session.errors"; exit 1; }
    echo "expected $line, got $answer"
    [ "$answer" = "$line" ] || failed=1
  done
  no_theorem 'interrupted retry'
  echo "error: can't empty $work/session/app.theorem.cache to check again. It may be a link or have files of yours. If so, give\
 another output" > "$work/errors"
  tail -c "+$((heard + 1))" "$work/session.errors" | diff - "$work/errors" || failed=1
  heard=$(stat -c %s "$work/session.errors")
}

answered() {
  local made moved bound repeated outcome
  if ! read -r -t 300 made <&"${COPROC[0]}" || ! read -r -t 300 moved <&"${COPROC[0]}" ||
    ! read -r -t 300 bound <&"${COPROC[0]}" || ! read -r -t 300 repeated <&"${COPROC[0]}" ||
    ! read -r -t 300 outcome <&"${COPROC[0]}"; then
    echo "the session ended"
    cat "$work/session.errors"
    exit 1
  fi
  # shellcheck disable=SC2053 # MADE may be a pattern
  if [[ "$made" != made:${1:+ $1} ]] || [ "$moved" != "moved:${2:+ $2}" ] || [ "$outcome" != "$3$misplaced" ] ||
    [ "$bound" != "fixed:${fixed:+ $fixed}" ] || [ "$repeated" != "again:${again:+ $again}" ]; then
    echo "$edit: expected \`$1\`, moved \`$2\`, fixed \`$fixed\`, again \`$again\` and $3$misplaced"
    cat "$work/session.errors"
    failed=1
  fi
  echo "$edit: $made, $moved, $bound, $repeated, $outcome"
  [ "$3" != failed ] || no_theorem "$edit"

  [ "$repeated" = again: ] || repeats=$((repeats + 1))

  # A cache of its own, so that nothing comes from an earlier step. This step isn't told to keep its proofs, so they are
  # about their own places, and those of the session mostly for any. The theorem has to be the same, byte for byte.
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
    if [ -e "$work/clean/app.theorem" ]; then
      echo "$edit: a failed clean step left a theorem"
      failed=1
    fi
  fi
  # The session has said the same, after what it said of the checks before.
  tail -c "+$((heard + 1))" "$work/session.errors" | diff - "$work/errors" || failed=1
  heard=$(stat -c %s "$work/session.errors")
}

# edited WHAT OLD NEW MADE [MOVED [OUTCOME]]: changes the first OLD in $edits, which is the source or an author's file.
edits=$app
edited() {
  edit=$1
  local text
  text=$(< "$edits")
  if [[ "$text" != *"$2"* ]]; then
    echo "$edit: $edits lacks \`$2\`"
    exit 1
  fi
  printf '%s\n' "${text/"$2"/"$3"}" > "$edits"
  echo >&"${COPROC[1]}"
  answered "$4" "${5:-}" "${6:-ok}"
}

# begins MADE [OPTION...]: starts the session over the source as it is. Only the session gets the options.
begins() {
  mkdir "$work/session"
  coproc "$RATTLE" "${theorem[@]}" "${@:2}" --incremental --output "$work/session/app.theorem" 2> "$work/session.errors"
  edit='the first check'
  answered "$1" '' ok
}

# stops: ends the session, so that another can begin.
stops() {
  local input=${COPROC[1]} process=$COPROC_PID
  exec {input}>&-
  wait "$process" || true
  rm -rf "$work/session"
  heard=0
}

ends() {
  stops
  exit $failed
}
