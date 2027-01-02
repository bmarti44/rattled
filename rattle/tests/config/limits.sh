#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: it says that `core` has a proof, that ARM64 declines at O3 and
# gives a verdict only with the baseline generator, it proves a program at a larger depth, and one verdict writes several
# executables. One test does it all. The old outputs that have to go are programs and lists, since nothing else may. As root, it
# says what it leaves out.

# Builds and proves programs in each way, at type depths below and above the default, and runs what it built.
set -euo pipefail

rattle=$(realpath -s "$RATTLE")
here=$(realpath -s "$(dirname "$0")")
work=$1
logic=(--logic-hashes "$(realpath -s "$LOGIC_HASHES")")
shift
while (($#)); do
  logic+=(--logic "$1=$(realpath -s "$2")")
  shift 2
done
mkdir -p "$work"
cd "$work"

# step DEPTH STEP OUTPUT ARGUMENT...
step() {
  "$rattle" "$2" --crate-name app --threads 8 --max-type-depth "$1" --output "$3" "${@:4}"
}

# refuses MESSAGE DEPTH STEP ARGUMENT...
refuses() {
  ! step "$2" "$3" refused "${@:4}" 2> errors && grep -qF -- "$1" errors ||
    { echo "$3 at depth $2 should say: $1"; cat errors; exit 1; }
}

# exit_with STATUS PROGRAM...
exit_with() {
  local program status
  for program in "${@:2}"; do
    status=0
    "$program" || status=$?
    [ $status = "$1" ] || { echo "$program exited with $status at depth $depth"; exit 1; }
  done
}

# An earlier program of this name. A verdict doesn't begin over anything else.
earlier() {
  printf '\177ELF, but old\n' > "$1"
}

# One verdict for several executables gives each the bytes that a step of its own gives it. If one can't be made, none is left.
several() {
  local together=(verdict unused "${logic[@]}" typing) level
  step $depth "${together[@]}" --each --output each-baseline.exe --baseline \
    --each --output each-dev.exe --no-fallback --bodies bodies \
    --each --output each-o3.exe -O3 --whole-program --bodies bodies
  for level in baseline dev o3; do cmp proved-$level.exe each-$level.exe; done
  # So that this would show it if two of them changed places.
  [ "$(sha256sum proved-{baseline,dev,o3}.exe | cut -d ' ' -f 1 | sort -u | wc -l)" = 3 ]
  [ ! -e unused ]

  # A value is never the start of another executable's options, even in the options of a group.
  step $depth "${together[@]}" --each --output --each --baseline
  cmp proved-baseline.exe ./--each
  rm ./--each

  together=(verdict "${logic[@]}" typing)
  refuses "only an executable's own options, so \`--threads\`" $depth "${together[@]}" --each --threads 1
  refuses "only an executable's own options, so \`typing\`" $depth "${together[@]}" --each typing
  refuses 'or another output' $depth "${together[@]}" --each --each --baseline
  refuses 'or another output' $depth "${together[@]}" --each --each --output refused.axioms
  refuses 'would overwrite an input' $depth "${together[@]}" --each --each --output bodies --baseline --each --output c.exe --bodies bodies
  refuses '`--no-fallback` needs `-O3`' $depth "${together[@]}" --each --each --output second.exe --baseline --no-fallback
  refuses 'only a verdict with no' $depth "${together[@]}" --mir --each --each --output second.exe
  # An invalid combination is refused before an interface is read or an output removed, even with a single group.
  earlier unchanged
  cp unchanged refused
  cp unchanged second.exe
  refuses 'takes no `--if-io-tests`' $depth "${together[@]}" --if-io-tests absent --each --baseline
  cmp unchanged refused
  refuses 'takes no `--if-io-tests`' $depth "${together[@]}" --if-io-tests absent --each --each --output second.exe
  cmp unchanged refused
  cmp unchanged second.exe

  if [ "$(id -u)" != 0 ]; then
    # The old executable in the first group can't be removed. Still clear the other group's program and lists.
    mkdir locked
    earlier locked/program
    chmod 555 locked
    earlier second.exe
    echo 'this verdict is conditional: its proofs may use these axioms' > second.exe.axioms
    echo 'function app::old' > second.exe.left_out
    refuses "can't remove locked/program" $depth "${together[@]}" --each --output locked/program --each --output second.exe
    chmod 755 locked
    rm locked/program
    rmdir locked
    [ ! -e second.exe ] && [ ! -e second.exe.axioms ] && [ ! -e second.exe.left_out ] || exit 1
  else
    echo "left out: an old executable that can't be removed, since root can remove any"
  fi

  # The second one here can't be built, and then can't be written.
  earlier refused
  earlier second.exe
  step $other bodies other.rtb app.rt
  refuses 'That is about second.exe, by a dev build' $depth "${together[@]}" --each --baseline --each --output second.exe --bodies other.rtb
  [ ! -e refused ]
  [ ! -e second.exe ]
  earlier refused
  refuses 'none/second.exe' $depth "${together[@]}" --each --baseline --each --output none/second.exe --baseline
  [ ! -e refused ]
  [ -z "$(find . -name '*.partial')" ]
}

# A program that passes a value of this depth through generic code, and returns 7.
write_program() {
  local level
  echo 'fn pass<T>(value: T) -> T { value }'
  echo 'struct Level1 { inner: u8 }'
  for ((level = 2; level <= $1; level++)); do
    echo "struct Level$level { inner: Level$((level - 1)) }"
  done
  echo 'fn main() -> u8 { let inner = 7;'
  for ((level = 1; level <= $1; level++)); do
    echo "let inner = Level$level { inner };"
  done
  echo 'let inner = pass(inner);'
  for ((level = $1; level >= 1; level--)); do
    echo "let Level$level { inner } = inner;"
  done
  echo 'inner }'
}

for depth in 12 160; do
  write_program $depth > app.rt
  other=$((depth + 1))
  refuses 'nests too deeply' $((depth - 1)) object --baseline app.rt

  step $depth mir mir app.rt
  step $depth mir --each app.rt
  cmp mir ./--each
  rm ./--each
  refuses 'only a verdict with no' $depth mir app.rt --each
  step $depth object object --baseline app.rt
  step $depth bodies bodies app.rt
  step $depth export export bodies
  step $depth object specialized bodies

  step $depth interpret outcome mir
  grep -qx 'returned 7' outcome
  step $depth link linked.exe --unproved object
  step $depth link specialized.exe --unproved specialized
  step $depth build baseline.exe --unproved --baseline app=app.rt
  step $depth build dev.exe --unproved app=app.rt
  cp bodies built.rtb
  step $depth build o3.exe --unproved -O3 --whole-program app=built.rti 2> notes
  # ARM64 has no optimizing generator yet, so it declines every function.
  if grep 'failed a check' notes || { [[ $(uname -m) != a*64 ]] && grep declined notes; }; then exit 1; fi

  step $depth contracts contracts "${logic[@]}" app.rt
  step $depth theorem theorem "${logic[@]}" --contracts contracts app.rt
  step $depth typing typing "${logic[@]}" theorem
  step $depth verdict proved-baseline.exe "${logic[@]}" --baseline typing 2> notes || { cat notes; exit 1; }
  if grep 'this is no verdict' notes; then exit 1; fi
  # The same theorem holds at a larger depth, where the types are checked again.
  step $other verdict proved-deeper.exe "${logic[@]}" --baseline typing 2> notes || { cat notes; exit 1; }
  if grep 'this is no verdict' notes; then exit 1; fi
  step $depth verdict proved-dev.exe "${logic[@]}" --no-fallback --bodies bodies typing
  # ARM64's theorem is only about what the baseline generator makes.
  if [[ $(uname -m) = a*64 ]]; then
    refuses 'a verdict goes only with the baseline generator' $depth verdict "${logic[@]}" -O3 --whole-program --bodies bodies typing
    refuses 'a verdict goes only with the baseline generator' $depth verdict "${logic[@]}" --fuel 1 --bodies bodies typing
    refuses 'has only one kind of executable' $depth verdict "${logic[@]}" typing --each --each --output second.exe
  else
    step $depth verdict proved-o3.exe "${logic[@]}" -O3 --whole-program --bodies bodies typing
    several
  fi

  step $depth codegen-interface layouts app.rt
  step $other codegen-interface other-layouts app.rt
  cmp layouts other-layouts

  mixed="was built with \`--max-type-depth $depth\`"
  refuses "mir $mixed" $other interpret mir
  refuses "object $mixed" $other link --unproved object
  refuses "object $mixed" $other imports object
  refuses "specialized $mixed" $other link --unproved specialized
  refuses "bodies $mixed" $other export bodies
  refuses "bodies $mixed" $other object bodies
  refuses "built.rtb $mixed" $other build --unproved -O3 app=built.rti
  # ARM64's only build with a verdict doesn't read them, so it gives the verdict of `proved-deeper.exe`.
  [[ $(uname -m) = a*64 ]] || refuses "bodies $mixed" $other verdict "${logic[@]}" --bodies bodies typing

  exit_with 7 ./*.exe
done

# This program builds a type of depth 300 as it runs, and overflows if that is too deep.
core=$here/../../library/core/src/lib.rt
"$rattle" interface --proved --library-crates core --crate-name core --output core.rti "$core"
while read -r depth outcome; do
  "$rattle" mir --proved --library-crates core --crate-name core --max-type-depth "$depth" --output core.mir "$core"
  step "$depth" mir mir --interface core.rti "$here/nested.rt"
  step "$depth" interpret outcome core.mir mir
  grep -q "^$outcome" outcome
done <<< '299 aborted
300 returned 0'
