#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# After an edit, a proof that starts from antt's files of an earlier one has to end as one from nothing does: with the
# same verdict, the same errors and the same bytes. antt's own test of that (antt/crates/antt/tests/incremental_oracle.rs)
# edits antt's text. This one edits crates, so it also asks for the modules that the compiler generates and their keys.
#
# `high` rests on `low`. Each edit is proved three times: from nothing, from the files of the crates as they are, and
# from those of all the edits before it.
source "$(dirname "$0")/../steps.sh"
crates=$(cd "$(dirname "$0")" && pwd)
core=$(cd "$crates/../../../library/core" && pwd)
library=core

# The crates are proved in folders of their own, with paths that are the same in each.
RATTLE=$(realpath "$RATTLE") LOGIC_HASHES=$(realpath "$LOGIC_HASHES") work=$(realpath "$work")
for ((index = 1; index < ${#libraries[@]}; index += 2)); do
  libraries[index]=${libraries[index]%%=*}=$(realpath "${libraries[index]#*=}")
done
logic=(--logic-hashes "$LOGIC_HASHES" "${libraries[@]}")
lem=(--axiom Prim.Axiom.lem)
options=()

step logic core "${logic[@]}" "${lem[@]}"
step interface core "$core/src/lib.rt"
step codegen-interface core "$core/src/lib.rt"
step contracts core "${logic[@]}" --checked-logic "$work/core.logic" "$core/src/lib.rt" \
  $(find -L "$core/specs" -name '*.antt' -printf '--antt %P=%p\n') \
  $(find -L "$core/proofs" -path '*/proofs/Impls*.antt' -printf '--antt ../proofs/%P=%p\n')

# antt_files FOLDER OPTION
antt_files() {
  [ ! -d "$1" ] || find "$1" -name '*.antt' -printf "$2 %P=%p\n" | sort
}

# said STEP CRATE ARGUMENT...: runs a step in the current folder, and keeps its status and what it says.
said() {
  local status=0
  "$RATTLE" "$1" --crate-name "$2" --library-crates core --threads 4 --output "out/$2.$1" "${@:3}" 2> "out/$2.$1.errors" ||
    status=$?
  echo $status > "out/$2.$1.status"
  return $status
}

proving() {
  said "$@" "${logic[@]}" --checked-logic "$work/core.logic" "${options[@]}" --untracked
}

# prove CRATE BELOW...
prove() {
  local name=$1 it source below=()
  source=("$name/src/lib.rt" --interface "$work/core.interface" --codegen-interface "$work/core.codegen-interface")
  below=(--contracts "$work/core.contracts")
  for it in "${@:2}"; do
    source+=(--interface "out/$it.interface" --codegen-interface "out/$it.codegen-interface")
    below+=(--contracts "out/$it.contracts")
  done
  said interface "$name" "${source[@]}" &&
    said codegen-interface "$name" "${source[@]}" &&
    proving contracts "$name" "${source[@]}" "${below[@]}" $(antt_files "$name/specs" --antt) &&
    proving theorem "$name" "${source[@]}" "${below[@]}" --contracts "out/$name.contracts" \
      $(antt_files "$name/proofs" --antt)
}

# Applies $edits to the crates in the current folder.
apply() {
  local index file text
  for ((index = 0; index < ${#edits[@]}; index += 3)); do
    file=${edits[index]}
    if [ -z "${edits[index + 1]}" ]; then
      printf '%s\n' "${edits[index + 2]}" > "$file"
      continue
    fi
    text=$(< "$file")
    [[ $text == *"${edits[index + 1]}"* ]] || { echo "$file doesn't have: ${edits[index + 1]}"; return 1; }
    printf '%s\n' "${text//"${edits[index + 1]}"/"${edits[index + 2]}"}" > "$file"
  done
}

# prove_in FOLDER [EARLIER]: proves the edited crates in a new folder, with antt's files of the proof in an earlier one.
prove_in() (
  mkdir -p "$work/$1/out"
  cd "$work/$1"
  cp -rL "$crates"/{low,high} .
  chmod -R u+w low high
  apply
  [ -z "${2:-}" ] || cp -r "$work/$2"/out/*.cache out
  touch began
  { prove low && prove high low; } || true
)

# Prints antt's files in a folder's `out`. Options of `find` choose among them.
files() {
  (cd "$work/$1" && find out -name '*.oantt' "${@:2}" | sort)
}

failed=0
wrong() {
  echo "WRONG: $1"
  failed=1
}

# ended FOLDER CRATE EXPECTED: whether that proof ended so. `-` is a pass, and all else is a part of its errors.
ended() {
  local out=$work/$1/out errors
  errors=$(cat "$out/$2".*.errors 2> /dev/null) || true
  if [ "$3" = - ]; then
    [ "$(cat "$out/$2.theorem.status" 2> /dev/null)" = 0 ] || { wrong "$2 is refused"; echo "$errors"; }
  elif [ "$(cat "$out/$2.theorem.status" 2> /dev/null)" = 0 ]; then
    wrong "$2 is accepted"
  elif ! grep -qF -- "$3" <<< "$errors"; then
    wrong "$2 isn't refused with: $3"
    echo "$errors"
  fi
}

# same_as_clean TITLE CLEAN FOLDER
same_as_clean() {
  local others
  diff -r -x '*.cache' "$work/$2/out" "$work/$3/out" > "$work/differs" ||
    { wrong "the proof from $1 isn't the one from nothing"; head -c 3000 "$work/differs"; }
  others=$(files "$2" | while read -r it; do cmp -s "$work/$2/$it" "$work/$3/$it" || echo "$it"; done)
  echo "from $1: made $(files "$3" -newer began | wc -l) of $(files "$2" | wc -l) files," \
    "and $(grep -c . <<< "$others") have other bytes than from nothing" $(head -n 5 <<< "$others")
}

# edited TITLE LOW HIGH [FILE OLD NEW]... LOW and HIGH say how each crate ends. With no OLD, the file is a new one.
number=0
edited() {
  local last=chain-$number
  number=$((number + 1))
  edits=("${@:4}")
  echo "== $1"
  prove_in "clean-$number" &
  prove_in "kept-$number" base &
  prove_in "chain-$number" "$last" &
  wait

  ended "clean-$number" low "$2"
  [ "$2" != - ] || ended "clean-$number" high "$3"
  same_as_clean 'the first files' "clean-$number" "kept-$number"
  same_as_clean 'the last files' "clean-$number" "chain-$number"
}

edits=()
prove_in base
prove_in chain-0 base

source=low/src/lib.rt specs=low/specs/Lib.antt proofs=low/proofs/Lib.antt

edited 'nothing' - -

# Bodies, proofs and definitions, each with its statement as it was.
edited 'another private body' - - $source 'x + 1' '1 + x'
edited 'a wrong private body' '`one_more` has goals' - $source 'x + 1' 'x + 2'
edited 'the same, one line further down' '`one_more` has goals' - $source 'x + 1' $'\n    x + 2'
edited 'another proof' - - $proofs 'weaker less = omega' 'weaker less = grind'
edited 'a wrong proof' 'proofs/Lib.antt' - $proofs 'weaker less = omega' 'weaker less = less'
edited 'a wrong invariant' '`count` has goals' - low/proofs/Invariants.antt 'now.i ≤ now.limit' 'now.i ≤ now.i'
edited 'a tactic with a lemma less' '`coded` has goals' - $proofs '(auto, code_is)' '(auto)'
edited 'another spelling of what proofs see into' - - $specs 'grown n = n + 1' 'grown n = 1 + n'
edited 'another meaning of it' '`one_more` has goals' - $specs 'grown n = n + 1' 'grown n = n + 2'
edited 'another meaning of what they see by a lemma' 'specs/Lib.antt' - $specs 'code n = n + 3' 'code n = n + 4'
edited 'the same, with the lemma' '`coded` has goals' - $specs 'n + 3' 'n + 4'
edited 'the same, with the function' - - $specs 'n + 3' 'n + 4' $source 'x + 3' 'x + 4'

# What `high` rests on.
edited 'a weaker contract' - '`grown` has goals' $source '{ x < result }' '{ x ≤ result }'
edited 'a stronger contract' - - $source 'pub fn unused() -> u8 {' 'pub fn unused() -> u8 ensures { result ≡ 3 } {'
edited 'another constant' - '`limit` has goals' $source 'LIMIT: u8 = 10' 'LIMIT: u8 = 9'
edited 'a wider field that is used' - 'u16' $source 'pub first: u8' 'pub first: u16'
edited 'a wider field that is not' - - $source 'pub second: u8' 'pub second: u16'
edited 'two fields in the other order' - - $source $'pub first: u8,\n    pub second: u8' $'pub second: u8,\n    pub first: u8'
edited 'a new private field' - 'side' $source 'pub struct Square {}' 'pub struct Square { side: u8 }'
edited 'an impl for another type' - - $source 'fn one_more' 'impl Shape for bool { fn sides(&self) -> u8 { 2 } } fn one_more'
edited 'a wrong one' 'impl-Shape-for-bool-sides' - $source 'fn one_more' \
  'impl Shape for bool { fn sides(&self) -> u8 { 9 } } fn one_more'
edited 'a method that comes before the one of an impl' - '`corners` has goals' $source 'fn one_more' \
  'impl Square { pub fn sides(&self) -> u8 { 9 } } fn one_more'
edited 'a function less' - - $source $'pub fn unused() -> u8 {\n    3\n}' ''
edited 'a function less that is used' - 'grow' $source 'pub fn grow' 'pub fn grew'
edited 'a new name of a private one' - - $source one_more next_one
edited 'a new function before the others' - - $source 'fn one_more' 'pub fn added(x: u8) -> u8 ensures { result ≡ x } { x } fn one_more'

# Which modules there are. The key of each file with an author's text has the names of all that are at the top.
more=$'from Prim.Native.Nat use ℕ\npub more : ℕ\nmore = 3'
edited 'a new module' - - $specs 'abbrev pub grown' $'pub mod Extra\nabbrev pub grown' low/specs/Extra.antt '' "$more"
edited "a module with a library's name" "begins a library's path" - \
  $specs 'abbrev pub grown' $'pub mod RattleLanguage\nabbrev pub grown' low/specs/RattleLanguage.antt '' "$more"

# The step's options. The last files are then of a proof that had them.
classically=$'from Prim.Axiom use lem\nfrom native.Bridge use le_prop\nclassically : 1 ≤ 9\n'
classically+=$'classically = elim (lem (1 ≤ 9) le_prop) [ yes it ↦ it | no _ ↦ omega ]\n\nweaker :'
options=("${lem[@]}")
edited 'an axiom that nothing uses' - -
edited 'a proof with an axiom' - - $proofs 'weaker :' "$classically"
options=()
edited 'the same, where it is not allowed' 'rests on the axiom' - $proofs 'weaker :' "$classically"
options=(--max-type-depth 64)
edited 'another limit' - -
options=()

edited 'nothing, after all that' - -
exit $failed
