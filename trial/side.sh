#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: the levels run side by side, and it prints what each step took.

# A compiler that always fails meets the contract, and so does one whose output always traps. This one is neither.
# At each level it compiles its own source, and the result then writes the same bytes.
set -euo pipefail
CRATES={crates} PATHS={paths} PROGRAM={program} out=$TEST_TMPDIR
tar c --format=ustar --dereference --hard-dereference -T "$PATHS" > "$out/sources"
mapfile -t crates < "$CRATES"
library=$(sed -n 's|=library/.*||p' "$CRATES" | paste -sd,)

# GNU's `time` also knows the memory. Without it the test is the same, but prints no figures.
has_time=$(command time -f yes true 2>&1) || has_time=
took() {
  local step=$1
  shift
  if [ "$has_time" = yes ]; then
    command time -a -o "$at/steps" -f "%e %U %S %M $step" "$@"
  else
    "$@"
  fi
}
print_steps() {
  [ ! -e "$at/steps" ] || awk '
    !/^[0-9.]+ [0-9.]+ [0-9.]+ [0-9]+ / { print "  " $0; next }
    { time = $1; work = $2 + $3; memory = $4 / 1024; all += time; worked += work; if (memory > most) most = memory }
    { $1 = $2 = $3 = $4 = ""; printf "  %7.1f s  %7.1f processor s  %5d MiB%s\n", time, work, memory, substr($0, 3) }
    END { printf "  %7.1f s  %7.1f processor s  %5d MiB at most in one process\n", all, worked, most }' "$at/steps"
}

mir() { took "$1 makes the MIR" "$2" mir --threads 8 --library-crates "$library" "${crates[@]}" < "$out/sources"; }
compile() { took "$1 compiles" "$2" compile --threads 8 --unproved $3 < "$out/mir"; }

level() {
  # Writing over a copy keeps it executable, even where chmod does nothing.
  # The program itself is read-only.
  cp /usr/bin/true "$at/next"
  compile "the program" "$PROGRAM" "$1" > "$at/next"

  mir "its result" "$at/next" | cmp - "$out/mir"
  compile "its result" "$at/next" "$1" | cmp - "$at/next"
}

at=$out
mir "the program" "$PROGRAM" > "$out/mir"
echo "before all levels:"
print_steps

# Each level has a folder of its own, also for what it says, so that no two are mixed.
names=(baseline default O3) options=(--baseline "" "-O3 --whole-program") started=() failed=()
for n in "${!names[@]}"; do
  at=$out/${names[n]}
  mkdir "$at"
  level "${options[n]}" > "$at/said" 2>&1 &
  started+=($!)
done
for n in "${!names[@]}"; do
  at=$out/${names[n]} status=0
  wait "${started[n]}" || status=$?
  if [ $status = 0 ]; then
    echo "${names[n]}: passed"
  else
    echo "${names[n]}: FAILED with status $status"
    failed+=("${names[n]}")
  fi
  print_steps
  cat "$at/said"
done
[ ${#failed[@]} = 0 ] || { echo "error: failed at ${failed[*]}"; exit 1; }
