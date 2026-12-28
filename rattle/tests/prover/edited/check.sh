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
  "$RATTLE" "$1" --proved --crate-name "$2" --library-crates core --threads 4 --output "out/$2.$1" "${@:3}" 2> "out/$2.$1.errors" ||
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

# Applies $edits to the crates in the current folder.
apply() {
  local index file text
  for ((index = 0; index < ${#edits[@]}; index += 3)); do
    file=${edits[index]}
    if [ -z "${edits[index + 1]}${edits[index + 2]}" ]; then
      rm -- "$file"
      continue
    elif [ -z "${edits[index + 1]}" ]; then
      printf '%s\n' "${edits[index + 2]}" > "$file"
      continue
    fi
    text=$(< "$file")
    [[ $text == *"${edits[index + 1]}"* ]] || { echo "$file doesn't have: ${edits[index + 1]}"; return 1; }
    printf '%s\n' "${text//"${edits[index + 1]}"/"${edits[index + 2]}"}" > "$file"
  done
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
  echo "$((SECONDS - began)) s"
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

# Bodies, proofs and definitions, each with its statement as it was.
most=12
edited 'another private body' - - $source 'x + 1' '1 + x'
edited 'a wrong private body' '`one_more` has goals' - $source 'x + 1' 'x + 2'
edited 'the same, one line further down' '`one_more` has goals' - $source 'x + 1' $'\n    x + 2'
most=4
edited 'another proof' - - $proofs 'weaker less = omega' 'weaker less = grind'
edited 'a wrong proof' 'proofs/Lib.antt' - $proofs 'weaker less = omega' 'weaker less = less'
edited 'a wrong invariant' '`count` has goals' - low/proofs/Invariants.antt 'now.i ≤ now.limit' 'now.i ≤ now.i'
edited 'a tactic with a lemma less' '`coded` has goals' - $proofs '(auto, code_is)' '(auto)'
edited 'another spelling of what proofs see into' - - $specs 'grown n = n + 1' 'grown n = (λ (m : ℕ). m + 1) n'
edited 'another meaning of it' '`one_more` has goals' - $specs 'grown n = n + 1' 'grown n = n + 2' \
  $specs 'grown n ≡ n + 1' 'grown n ≡ n + 2'
edited 'another meaning of what they see by a lemma' 'specs/Lib.antt' - $specs 'code n = n + 3' 'code n = n + 4'
edited 'the same, with the lemma' '`coded` has goals' - $specs 'n + 3' 'n + 4'
edited 'the same, with the function' - '`eight` has goals' $specs 'n + 3' 'n + 4' $source 'x + 3' 'x + 4'

# What `high` rests on.
edited 'a weaker contract' - '`grown` has goals' $source '{ x < result }' '{ x ≤ result }'
edited 'a stronger contract' - - $source 'pub fn unused() -> u8 {' 'pub fn unused() -> u8 ensures { result ≡ 3 } {'
edited 'another constant' - '`limit` has goals' $source 'LIMIT: u8 = 10' 'LIMIT: u8 = 9'
edited 'a wider field that is used' - 'u16' $source 'pub first: u8' 'pub first: u16'
edited 'a wider field that is not' - - $source 'pub second: u8' 'pub second: u16'
edited 'two fields in the other order' - - $source $'pub first: u8,\n    pub second: u8' $'pub second: u8,\n    pub first: u8'
edited 'a new private field' - 'private fields' $source 'pub struct Square {}' 'pub struct Square { side: u8 }'
edited 'an impl for another type' - - $source 'fn one_more' 'impl Shape for bool { fn sides(&self) -> u8 { 2 } } fn one_more'
edited 'a wrong one' 'impl-Shape-for-bool-sides' - $source 'fn one_more' \
  'impl Shape for bool { fn sides(&self) -> u8 { 9 } } fn one_more'
edited 'a method that comes before the one of an impl' - '`corners` has goals' $source 'fn one_more' \
  'impl Square { pub fn sides(&self) -> u8 { 9 } } fn one_more'
edited 'a function less' - - $source $'pub fn unused() -> u8 {\n    3\n}' ''
edited 'a function less that is used' - 'grow' $source 'pub fn grow' 'pub fn grew'
edited 'a new name of a private one' - - $source one_more next_one
edited 'a new function before the others' - - $source 'fn one_more' 'pub fn added(x: u8) -> u8 ensures { result ≡ x } { x } fn one_more'

# What a text of `low` means to the texts above that name nothing of it. These are the shapes of upstream's rows C87, C107
# and C112 (antt/docs/soundness-record.md), in which antt took a stale file.
edited 'an operator that binds to the other side' - '`folded` has goals' low/specs/Folded.antt infixl infixr
edited 'one that binds less than others' - - low/specs/Folded.antt 'infixl 65' 'infixl 45'
edited 'another meaning of the operator' - '`folded_in_specs` has goals' low/specs/Folded.antt 'a + 2 * b' 'a + 3 * b'
edited 'a set of lemmas with one less' - '`eight` has goals' $specs '(code_is, grown_is)' '(grown_is)'
edited 'another instance' - '`six` has goals' $specs 'by = 2' 'by = 3'
edited 'an instance less' - 'specs/Lib.antt' $specs 'instance abbrev' abbrev
edited 'two instances' - - $specs 'abbrev pub scaled' $'instance abbrev pub unusual : Scale\nunusual = record { by = 3 }\n\nabbrev pub scaled'
edited 'two lines that apply a module, the other way round' - - $specs \
  $'from Taken 2 use kth as second\npub from Taken 1 use kth' $'pub from Taken 1 use kth\nfrom Taken 2 use kth as second'
edited 'the same lines, each with the argument of the other' - '`one` has goals' $specs \
  $'from Taken 2 use kth as second\npub from Taken 1 use kth' $'from Taken 1 use kth as second\npub from Taken 2 use kth'
most=4
edited 'one of them less' - - $specs $'from Taken 2 use kth as second\n' ''
edited 'two definitions with one name' 'proofs/Lib.antt' - $proofs $'\nweaker :' $'\nweaker : ℕ\nweaker = 3\n\nweaker :'

# Which modules there are. The key of each file with an author's text has the names of all that are at the top.
more=$'from Prim.Native.Nat use ℕ\npub more : ℕ\nmore = 3'
edited 'a new module' - - $specs 'abbrev pub grown' $'pub mod Another\nabbrev pub grown' low/specs/Another.antt '' "$more"
edited 'a module less' - - $specs $'pub mod Extra\n' '' low/specs/Extra.antt '' ''
edited 'a module less that is used' 'specs/Lib.antt' - low/specs/Folded.antt '' ''
edited "a module with a library's name" "begins a library's path" - \
  $specs 'abbrev pub grown' $'pub mod RattleLanguage\nabbrev pub grown' low/specs/RattleLanguage.antt '' "$more"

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
