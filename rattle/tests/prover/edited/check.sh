#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# After an edit, a proof that starts from antt's files of an earlier one has to end as one from nothing does: with the
# same verdict, the same errors and the same bytes. antt's own test of that (antt/crates/antt/tests/incremental_oracle.rs)
# edits antt's text. This one edits crates, so it also asks for the modules that the compiler generates and their keys.
#
# `high` rests on `mid`, which only passes things on, and on `low`, which has nearly all edits. Each is proved four times:
# from nothing, from the files of the crates as they are, from those of all the edits before it, and from a mix of both, as
# a store that is asked file by file could give one.
source "$(dirname "$0")/../steps.sh"
crates=$(cd "$(dirname "$0")" && pwd)
source "$crates/edits.sh"
core=$(cd "$crates/../../../library/core" && pwd)
library=core

# The crates are proved in folders of their own, with paths that are the same in each.
RATTLE=$(realpath "$RATTLE") LOGIC_HASHES=$(realpath "$LOGIC_HASHES") work=$(realpath "$work")
for ((index = 1; index < ${#libraries[@]}; index += 2)); do
  libraries[index]=${libraries[index]%%=*}=$(realpath "${libraries[index]#*=}")
done
logic=(--logic-hashes "$LOGIC_HASHES" "${libraries[@]}")
lem=(--axiom Prim.Axiom.lem)

# What `edited` gives to each proving step, and to those of `low` alone.
options=() options_of_low=()

# How many files the next edit may have antt make again, if it starts from the first files. `edited` forgets it.
# The first edit changes nothing, so there it holds for all kinds of kept files.
most=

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
  AT="$number ${BASH_LINENO[*]}" "$RATTLE" "$1" --proved --crate-name "$2" --library-crates core --threads 4 --output "out/$2.$1" "${@:3}" 2> "out/$2.$1.errors" ||
    status=$?
  echo $status > "out/$2.$1.status"
  return $status
}

proving() {
  local own=()
  [ "$2" != low ] || own=("${options_of_low[@]}")
  said "$@" "${logic[@]}" --checked-logic "$work/core.logic" "${options[@]}" "${own[@]}" --untracked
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

# prove_in FOLDER [EARLIER [OTHER]]: proves the edited crates in a new folder, with antt's files of the proof in EARLIER. For
# about half of them, by their names and the edit's number, those in OTHER take their place.
prove_in() (
  mkdir -p "$work/$1/out"
  cd "$work/$1"
  cp -rL "$crates"/{low,mid,high} .
  chmod -R u+w low mid high
  apply
  [ -z "${2:-}" ] || cp -r "$work/$2"/out/*.cache out
  [ -z "${3:-}" ] || files "$3" | while read -r it; do
    (($(cksum <<< "$number $it" | cut -d ' ' -f 1) % 2)) || cp "$work/$3/$it" "$it" 2> /dev/null || true
  done
  touch began
  { prove low && prove mid low && prove high low mid; } || true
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

# passed FOLDER CRATE...
passed() {
  local it
  for it in "${@:2}"; do
    [ "$(cat "$work/$1/out/$it.theorem.status" 2> /dev/null)" = 0 ] || return 1
  done
}

# ended FOLDER EXPECTED CRATE...: whether their proofs ended so. `-` is a pass, and all else is a part of the errors.
ended() {
  local it errors
  errors=$(for it in "${@:3}"; do cat "$work/$1/out/$it".*.errors 2> /dev/null || true; done)
  if [ "$2" = - ]; then
    passed "$1" "${@:3}" || { wrong "refused: ${*:3}"; head -c 3000 <<< "$errors"; }
  elif passed "$1" "${@:3}"; then
    wrong "accepted: ${*:3}"
  elif ! grep -qF -- "$2" <<< "$errors"; then
    wrong "not refused with $2: ${*:3}"
    head -c 3000 <<< "$errors"
  fi
}

# same_as_clean TITLE CLEAN FOLDER
same_as_clean() {
  local others more made
  diff -r -x '*.cache' "$work/$2/out" "$work/$3/out" > "$work/differs" ||
    { wrong "the proof from $1 isn't the one from nothing"; head -c 3000 "$work/differs"; }
  others=$(files "$2" | while read -r it; do cmp -s "$work/$2/$it" "$work/$3/$it" || echo "$it"; done)
  more=$(comm -13 <(files "$2") <(files "$3"))
  made=$(files "$3" -newer "$work/$3/began" | wc -l)
  if [ "$1" = 'the first files' ] || [ $number = 1 ]; then
    [ "$made" -le "${most:-$made}" ] || wrong "$made files were made, and no more than $most should be"
  fi
  [ -z "$others" ] || wrong 'files have other bytes than from nothing'
  echo "from $1: made $made of $(files "$2" | wc -l) files," \
    "$(grep -c . <<< "$others") have other bytes than from nothing" $(head -n 3 <<< "$others") \
    "and $(grep -c . <<< "$more") are left over" $(head -n 3 <<< "$more")
}

# edited TITLE LOW ABOVE [FILE OLD NEW]... LOW and ABOVE say how `low` and the crates above it end. With no OLD, the file is
# a new one, and with no NEW either, it goes.
number=0
edited() {
  local last=chain-$number began=$SECONDS
  number=$((number + 1))
  edits=("${@:4}")
  echo "== $1"
  prove_in "clean-$number" &
  prove_in "kept-$number" base &
  prove_in "chain-$number" "$last" &
  prove_in "mixed-$number" "$last" base &
  wait

  ended "clean-$number" "$2" low
  [ "$2" != - ] || ended "clean-$number" "$3" mid high
  same_as_clean 'the first files' "clean-$number" "kept-$number"
  same_as_clean 'the last files' "clean-$number" "chain-$number"
  same_as_clean 'a mix' "clean-$number" "mixed-$number"
  echo "$((SECONDS - began)) s for number $number"
  most=
}

edits=()
prove_in base
ended base - low mid high
[ $failed = 0 ] || exit 1
prove_in chain-0 base

source=low/src/lib.rt specs=low/specs/Lib.antt proofs=low/proofs/Lib.antt

most=0
edited 'nothing' - -

each_edit

# The step's options. The last files are then of a proof that had them.
classically=(
  $proofs 'from std.Logic use inl, inr' $'from std.Logic use inl, inr\nfrom Prim.Axiom use lem\nfrom native.Bridge use le_prop'
  $proofs 'weaker :' $'classically : 1 ≤ 9\nclassically = elim (lem (1 ≤ 9) le_prop) [ yes it ↦ it | no _ ↦ omega ]\n\nweaker :'
)
options=("${lem[@]}")
most=0
edited 'an axiom that nothing uses' - -
edited 'a proof with an axiom' - - "${classically[@]}"
options=()
edited 'the same, where it is not allowed' 'rests on the axiom' - "${classically[@]}"
# `mid` only passes the lemma on, so it has to pass on that it rests on the axiom.
by_lem=(
  $specs 'from std.Path' $'from Prim.Axiom use lem\nfrom Prim.Native.Nat use ◌≤◌\nfrom native.Bridge use le_prop\nfrom std.Path'
  $specs 'code_is n = refl' 'code_is n = elim (lem (1 ≤ 9) le_prop) [ yes _ ↦ refl | no _ ↦ refl ]'
)
options=("${lem[@]}")
edited 'a lemma with an axiom' - - "${by_lem[@]}"
options=() options_of_low=("${lem[@]}")
edited 'the same, where only `low` may use it' - 'the axiom' "${by_lem[@]}"
options_of_low=()
edited 'the same, where nothing may' 'rests on the axiom' - "${by_lem[@]}"
options=(--max-type-depth 64)
edited 'another limit' - -
options=()

most=0
edited 'nothing, after all that' - -

# A step believes antt's files beside its output, and no kernel checks them again. So whoever can write there can have a
# false contract accepted. These files say what antt found for the stronger contract, under the key of the weaker one. No
# build takes such files from elsewhere today. A way to do so has to refuse these, and changes what is expected here.
echo '== a forged store'
edits=($source '{ x < result }' '{ x ≤ result }')
prove_in weaker
ended weaker '`grown` has goals' high
cp -r "$work/base" "$work/store"
chmod -R u+w "$work/store"
python3 -B "$crates/forge.py" "$work/base/out" "$work/weaker/out" "$work/store/out"
prove_in forged store
ended forged - low mid high
if (failed=0; same_as_clean 'a forged store' weaker forged > "$work/noticed" && [ $failed = 0 ]); then
  wrong 'the comparison took a forged proof for the one from nothing'
fi
exit $failed
