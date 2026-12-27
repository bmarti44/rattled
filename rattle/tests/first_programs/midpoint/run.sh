#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Follows docs/FIRST_PROGRAM.md: each state of its program does what the page says, and the page shows the same text.
set -euo pipefail

top=$PWD rattle=$(realpath -s "$RATTLE") here=$PWD/tests/first_programs/midpoint
guide=$(< docs/FIRST_PROGRAM.md)
mkdir -p "$1/release/build" "$1/midpoint/src"
cd "$1"
cp -L "$top/rattle-run" release
ln -s "$rattle" release/build/rattle
ln -s "$top/bazel/release" release/build/release
export PATH=$PWD/release:$PATH

# in_guide TEXT: the page has it, as whole lines.
in_guide() {
  [[ $guide == *$'\n'"$1"$'\n'* ]] || { echo "docs/FIRST_PROGRAM.md doesn't show this:"; echo "$1"; exit 1; }
}

# takes FILE PATH: the reader's file is this one now, without the comment at its top. The page shows `main` once.
takes() {
  tail -n +4 "$here/$1" > "midpoint/$2"
  in_guide "$(sed '/^#\[unconfined\]$/,/^$/d' "midpoint/$2")"
}

# runs STATUS OUT ERR COMMAND...: it ends with this status, and prints just these texts.
runs() {
  local status=0
  "${@:4}" > out 2> err || status=$?
  if [ "$status" != "$1" ] || [ "$(< out)" != "$2" ] || [ "$(< err)" != "$3" ]; then
    echo "$*: status $status"
    cat out err
    exit 1
  fi
}

# refuses FILE: rattle-run gives no program, and its error has the lines of this file. `...` stands for others.
refuses() {
  in_guide "$(< "$here/$1")"
  if rattle-run midpoint > out 2> err; then
    echo "$1: it should have failed"
    exit 1
  fi
  while read -r line; do
    if [ "$line" != ... ] && ! grep -qF -- "$line" err; then
      echo "$1: the error doesn't have: $line"
      cat out err
      exit 1
    fi
  done < "$here/$1"
  [ ! -s out ]
}

# 1. It runs safely.
takes runs.rt src/main.rt
in_guide "$(< midpoint/src/main.rt)"
note="note: this build checks no proof, so no theorem covers it"
overflow="panicked at midpoint/src/main.rt:8:6:
attempt to add with overflow"
both="$note
4
$overflow"
in_guide "$both"
runs 132 "$both" "" bash -c "rattle-run --unproved midpoint 2>&1"

# 2. Its safety is proved.
refuses runs.txt
takes safe.rt src/main.rt
proved="rattle-run: proved that each function of midpoint is safe and keeps its contract, in a development build. Only verdict.sh gives a verdict that counts."
in_guide "$proved
3
150"
# On ARM64 the compiler notes two things before that.
if [ "$(uname -m)" = aarch64 ]; then
  proved="note: this is no verdict: on this target no theorem covers an executable yet, and only the proofs about the program's MIR were checked
note: this target has no optimizing generator yet, so only the library's intermediate code is optimized
$proved"
fi
runs 0 "3
150" "$proved" rattle-run midpoint

# 3. It does what its contract says.
takes promises.rt src/main.rt
refuses promises.txt
takes keeps.rt src/main.rt
in_guide "$(tail -n 1 <<< "$proved")
4
150"
runs 0 "4
150" "$proved" rattle-run midpoint
sed -i 's/^fn midpoint/#[total]\n&/' midpoint/src/main.rt
runs 0 "4
150" "$proved" rattle-run midpoint
takes keeps.rt src/main.rt
sed -i 's/midpoint(3, 5)/midpoint(5, 3)/' midpoint/src/main.rt
refuses swapped.txt

# A clause that is spelled wrong is one error, though the compiler checks its text twice.
for wrong in '==' '=' '<='; do
  takes keeps.rt src/main.rt
  sed -i "s/result ≡/result $wrong/" midpoint/src/main.rt
  if rattle-run midpoint 2> err || ! grep -qx 'found 1 error' err; then
    echo "$wrong: it should be one error"
    cat err
    exit 1
  fi
done
sed -i 's/low ≤ high/low == high/' midpoint/src/main.rt
if rattle-run midpoint 2> err || ! grep -qx 'found 2 errors' err; then
  echo "two clauses are wrong"
  cat err
  exit 1
fi

# Without proofs, it needs a permission for its contract, and nothing checks that.
takes keeps.rt src/main.rt
sed -i '1i #![allow(unproved_code)]' midpoint/src/main.rt
runs 0 "4
150" "$note" rattle-run --unproved midpoint
echo passed
